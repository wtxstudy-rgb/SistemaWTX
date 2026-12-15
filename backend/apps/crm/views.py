from collections import defaultdict
from decimal import Decimal

from django.db.models import Count, F, Q, Sum, Window
from django.db.models.functions import RowNumber
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.audit import log_action
from apps.core.mixins import RoleActionsMixin, TenantScopedMixin
from apps.core.params import int_param

from .models import Contact, FollowUpTask, Interaction, Stage
from .serializers import ContactSerializer, InteractionSerializer, MoveSerializer, TaskSerializer

BOARD_LIMIT_PER_STAGE = 100


class ContactViewSet(RoleActionsMixin, TenantScopedMixin, viewsets.ModelViewSet):
    serializer_class = ContactSerializer
    queryset = Contact.objects.select_related("responsible")
    required_feature = "customers"

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if search := params.get("search", "").strip():
            qs = qs.filter(Q(name__icontains=search) | Q(email__icontains=search) | Q(phone__icontains=search))
        for field in ("kind", "stage", "origin"):
            if value := params.get(field):
                qs = qs.filter(**{field: value})
        if (responsible := int_param(params, "responsible")) is not None:
            qs = qs.filter(responsible_id=responsible)
        return qs

    def perform_create(self, serializer):
        from apps.billing.limits import enforce_contacts

        enforce_contacts(self.request.user.company)
        contact = serializer.save(company=self.request.user.company)
        log_action("contact.created", request=self.request, target=contact)

    def perform_destroy(self, instance):
        log_action("contact.deleted", request=self.request, target=instance, name=instance.name)
        instance.delete()

    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        """Move o contato de etapa no funil (usado pelo arrastar-e-soltar do Kanban)."""
        contact = self.get_object()
        data = MoveSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        previous = contact.stage
        contact.move_to(data.validated_data["stage"], data.validated_data["lost_reason"])
        log_action("contact.moved", request=request, target=contact, from_stage=previous, to_stage=contact.stage)
        return Response(self.get_serializer(contact).data)

    @action(detail=False, methods=["get"])
    def board(self, request):
        """Quadro Kanban: contatos agrupados por etapa, com contagem real e valor total de cada coluna."""
        qs = self.filter_queryset(self.get_queryset())
        # Contagem e valor de todas as colunas em uma consulta...
        totals = {
            row["stage"]: row
            for row in qs.order_by().values("stage").annotate(count=Count("id"), total=Sum("deal_value"))
        }
        # ...e os cartões de todas as colunas em outra (os BOARD_LIMIT_PER_STAGE mais recentes de cada etapa).
        recent_first = [F("stage_changed_at").desc(), F("id").desc()]
        ranked = qs.annotate(_pos=Window(expression=RowNumber(), partition_by=[F("stage")], order_by=recent_first))
        by_stage = defaultdict(list)
        for contact in ranked.filter(_pos__lte=BOARD_LIMIT_PER_STAGE).order_by("-stage_changed_at", "-id"):
            by_stage[contact.stage].append(contact)
        columns = [
            {
                "stage": value,
                "label": label,
                "count": totals.get(value, {}).get("count", 0),
                "total_value": f"{Decimal(totals.get(value, {}).get('total') or 0):.2f}",
                "contacts": self.get_serializer(by_stage.get(value, []), many=True).data,
            }
            for value, label in Stage.choices
        ]
        return Response({"columns": columns, "limit_per_stage": BOARD_LIMIT_PER_STAGE})


class InteractionViewSet(
    RoleActionsMixin,
    TenantScopedMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = InteractionSerializer
    queryset = Interaction.objects.select_related("author")
    required_feature = "customers"

    def get_queryset(self):
        qs = super().get_queryset()
        if (contact := int_param(self.request.query_params, "contact")) is not None:
            qs = qs.filter(contact_id=contact)
        return qs

    def perform_create(self, serializer):
        serializer.save(company=self.request.user.company, author=self.request.user)


class TaskViewSet(RoleActionsMixin, TenantScopedMixin, viewsets.ModelViewSet):
    serializer_class = TaskSerializer
    queryset = FollowUpTask.objects.select_related("contact")
    required_feature = "customers"
    delete_role = "staff"

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if (contact := int_param(params, "contact")) is not None:
            qs = qs.filter(contact_id=contact)
        if (done := params.get("done")) in ("0", "1"):
            qs = qs.filter(done=done == "1")
        if params.get("mine") == "1":
            qs = qs.filter(assigned_to=self.request.user)
        return qs
