from django.db.models import Q
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.audit import log_action
from apps.core.mixins import RoleActionsMixin, TenantScopedMixin
from apps.core.permissions import HasCompany
from apps.crm.models import Contact

from . import services
from .backends import email_configured, sms_configured, sms_provider
from .models import Campaign, Channel, ContactConsent, Message, MessageTemplate
from .rendering import VARIABLES
from .serializers import (
    AudienceSerializer, BulkConsentSerializer, CampaignSerializer, ConsentSerializer, MessageSerializer,
    MessageTemplateSerializer, SendSerializer,
)

FEATURE = "messaging"


def _fail(exc):
    raise ValidationError({"detail": str(exc)})


class TemplateViewSet(RoleActionsMixin, TenantScopedMixin, viewsets.ModelViewSet):
    serializer_class = MessageTemplateSerializer
    queryset = MessageTemplate.objects.all()
    required_feature = FEATURE
    write_role = "manager"

    def get_queryset(self):
        qs = super().get_queryset()
        if channel := self.request.query_params.get("channel"):
            qs = qs.filter(channel=channel)
        return qs

    def perform_destroy(self, instance):
        if instance.campaigns.exists():
            raise ValidationError({"detail": "Este modelo é usado em campanhas e não pode ser excluído."})
        instance.delete()


class CampaignViewSet(RoleActionsMixin, TenantScopedMixin, viewsets.ModelViewSet):
    serializer_class = CampaignSerializer
    queryset = Campaign.objects.select_related("template")
    required_feature = FEATURE
    write_role = "manager"

    def _only_draft(self, campaign):
        if campaign.status != Campaign.Status.DRAFT:
            raise ValidationError({"detail": "Campanha já enviada para a fila não pode ser alterada."})

    def perform_update(self, serializer):
        self._only_draft(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._only_draft(instance)
        instance.delete()

    @action(detail=True, methods=["post"])
    def enqueue(self, request, pk=None):
        campaign = self.get_object()
        try:
            result = services.queue_campaign(campaign)
        except services.MessagingError as exc:
            _fail(exc)
        log_action("messaging.campaign_queued", request=request, target=campaign, **result)
        return Response({**result, "campaign": self.get_serializer(campaign).data})

    @action(detail=True, methods=["get"])
    def preview(self, request, pk=None):
        """Quantos contatos receberiam a campanha agora (sem enviar nada)."""
        campaign = self.get_object()
        company = request.user.company
        contacts = Contact.objects.for_company(company).select_related("messaging_consent")
        if campaign.audience_stage:
            contacts = contacts.filter(stage=campaign.audience_stage)
        if campaign.audience_kind:
            contacts = contacts.filter(kind=campaign.audience_kind)
        eligible = skipped = 0
        for contact in contacts.iterator():
            try:
                services.build_message(company, campaign.template, contact=contact, kind=campaign.kind)
                eligible += 1
            except services.MessagingError:
                skipped += 1
        return Response({"eligible": eligible, "skipped": skipped})


class MessageViewSet(RoleActionsMixin, TenantScopedMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = MessageSerializer
    queryset = Message.objects.select_related("contact", "campaign")
    required_feature = FEATURE
    write_role = "manager"

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        for field in ("status", "channel", "kind"):
            if value := params.get(field):
                qs = qs.filter(**{field: value})
        if campaign := params.get("campaign"):
            qs = qs.filter(campaign_id=campaign) if campaign.isdigit() else qs.none()
        return qs

    @action(detail=True, methods=["post"])
    def requeue(self, request, pk=None):
        message = self.get_object()
        if message.status not in (Message.Status.FAILED, Message.Status.SKIPPED):
            raise ValidationError({"detail": "Só mensagens que falharam ou não foram enviadas podem ser reenviadas."})
        try:
            services.ensure_capacity(message.company, message.channel)
        except services.MessagingError as exc:
            _fail(exc)
        Message.objects.filter(pk=message.pk).update(status=Message.Status.QUEUED, attempts=0, error="")
        message.refresh_from_db()
        return Response(self.get_serializer(message).data)


class SendView(RoleActionsMixin, viewsets.ViewSet):
    """Envia uma mensagem avulsa a UM contato do CRM (nunca a endereços livres: evita uso como disparador de spam)."""

    required_feature = FEATURE
    write_role = "staff"

    def create(self, request):
        data = SendSerializer(data=request.data, context={"request": request})
        data.is_valid(raise_exception=True)
        try:
            message = services.queue_message(
                request.user.company, data.validated_data["template"],
                contact=data.validated_data["contact"], kind=data.validated_data["kind"],
            )
        except services.MessagingError as exc:
            _fail(exc)
        return Response(MessageSerializer(message).data, status=status.HTTP_201_CREATED)


class AudienceViewSet(RoleActionsMixin, TenantScopedMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """Contatos do CRM com a situação de autorização para receber promoções."""

    serializer_class = AudienceSerializer
    queryset = Contact.objects.select_related("messaging_consent").order_by("name")
    required_feature = FEATURE
    write_role = "manager"

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if search := params.get("search", "").strip():
            qs = qs.filter(Q(name__icontains=search) | Q(email__icontains=search) | Q(phone__icontains=search))
        match params.get("consent"):
            case "email":
                qs = qs.filter(messaging_consent__email_promo=True, messaging_consent__unsubscribed_at__isnull=True)
            case "sms":
                qs = qs.filter(messaging_consent__sms_promo=True, messaging_consent__unsubscribed_at__isnull=True)
            case "none":
                qs = qs.filter(Q(messaging_consent__isnull=True) | (Q(messaging_consent__email_promo=False) & Q(messaging_consent__sms_promo=False)))
            case "unsubscribed":
                qs = qs.filter(messaging_consent__unsubscribed_at__isnull=False)
        return qs

    @action(detail=True, methods=["post"])
    def consent(self, request, pk=None):
        contact = self.get_object()
        data = ConsentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.set_consent(contact, **data.validated_data)
        log_action("messaging.consent_set", request=request, target=contact, **data.validated_data)
        contact = self.get_queryset().get(pk=contact.pk)
        return Response(self.get_serializer(contact).data)

    @action(detail=False, methods=["post"], url_path="bulk-consent")
    def bulk_consent(self, request):
        data = BulkConsentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        ids = data.validated_data.pop("contacts")
        contacts = list(Contact.objects.for_company(request.user.company).filter(pk__in=ids))
        for contact in contacts:
            services.set_consent(contact, **data.validated_data)
        log_action("messaging.consent_bulk", request=request, count=len(contacts), **data.validated_data)
        return Response({"updated": len(contacts)})


@api_view(["GET"])
@permission_classes([IsAuthenticated, HasCompany])
def status_view(request):
    company = request.user.company
    return Response({
        "variables": VARIABLES,
        "email": {"configured": email_configured()},
        "sms": {"configured": sms_configured(), "provider": sms_provider()},
        "usage": services.usage(company),
        "enabled": services.channel_allowed(company, Channel.EMAIL),
    })
