from rest_framework import serializers

from apps.core.serializers import TenantPrimaryKeyField
from apps.crm.models import Contact, Kind as ContactKind, Stage

from .models import Campaign, Channel, Kind, Message, MessageTemplate


class MessageTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageTemplate
        fields = ("id", "name", "channel", "subject", "body", "html_body", "created_at", "updated_at")
        read_only_fields = ("created_at", "updated_at")
        extra_kwargs = {"body": {"max_length": 5000}, "html_body": {"max_length": 100_000}}

    def validate(self, attrs):
        channel = attrs.get("channel", getattr(self.instance, "channel", None))
        subject = attrs.get("subject", getattr(self.instance, "subject", ""))
        body = attrs.get("body", getattr(self.instance, "body", ""))
        if channel == Channel.EMAIL and not subject.strip():
            raise serializers.ValidationError({"subject": "Informe o assunto do e-mail."})
        if channel == Channel.SMS:
            if len(body) > 480:
                raise serializers.ValidationError({"body": "SMS aceita no máximo 480 caracteres."})
            attrs["subject"], attrs["html_body"] = "", ""
        if self.instance and "channel" in attrs and attrs["channel"] != self.instance.channel and self.instance.campaigns.exists():
            raise serializers.ValidationError({"channel": "Este modelo já é usado em campanhas; crie outro modelo para mudar o canal."})
        company = self.context["request"].user.company
        name = attrs.get("name")
        if name is not None:
            clash = MessageTemplate.objects.for_company(company).filter(name=name)
            if self.instance:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise serializers.ValidationError({"name": "Já existe um modelo com este nome."})
        return attrs


class CampaignSerializer(serializers.ModelSerializer):
    template = TenantPrimaryKeyField(queryset=MessageTemplate.objects.all())
    template_name = serializers.CharField(source="template.name", read_only=True)
    channel = serializers.CharField(source="template.channel", read_only=True)

    class Meta:
        model = Campaign
        fields = (
            "id", "name", "kind", "template", "template_name", "channel", "audience_stage", "audience_kind",
            "scheduled_at", "status", "queued_count", "skipped_count", "queued_at", "created_at",
        )
        read_only_fields = ("status", "queued_count", "skipped_count", "queued_at", "created_at")

    def validate_audience_stage(self, value):
        if value and value not in Stage.values:
            raise serializers.ValidationError("Etapa inválida.")
        return value

    def validate_audience_kind(self, value):
        if value and value not in ContactKind.values:
            raise serializers.ValidationError("Tipo inválido.")
        return value


class MessageSerializer(serializers.ModelSerializer):
    contact_name = serializers.CharField(source="contact.name", read_only=True, default=None)
    campaign_name = serializers.CharField(source="campaign.name", read_only=True, default=None)

    class Meta:
        model = Message
        fields = (
            "id", "channel", "kind", "to", "subject", "body", "status", "attempts", "error", "backend",
            "scheduled_at", "sent_at", "created_at", "contact", "contact_name", "campaign", "campaign_name",
        )
        read_only_fields = fields


class SendSerializer(serializers.Serializer):
    template = TenantPrimaryKeyField(queryset=MessageTemplate.objects.all())
    contact = TenantPrimaryKeyField(queryset=Contact.objects.all())
    kind = serializers.ChoiceField(choices=[Kind.TRANSACTIONAL, Kind.ALERT, Kind.PROMO], default=Kind.TRANSACTIONAL)


class AudienceSerializer(serializers.ModelSerializer):
    email_promo = serializers.SerializerMethodField()
    sms_promo = serializers.SerializerMethodField()
    unsubscribed = serializers.SerializerMethodField()
    consent_source = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = ("id", "name", "email", "phone", "stage", "kind", "email_promo", "sms_promo", "unsubscribed", "consent_source")

    def _consent(self, obj):
        return getattr(obj, "messaging_consent", None) if hasattr(obj, "messaging_consent") else None

    def get_email_promo(self, obj):
        c = self._consent(obj)
        return bool(c and c.email_promo)

    def get_sms_promo(self, obj):
        c = self._consent(obj)
        return bool(c and c.sms_promo)

    def get_unsubscribed(self, obj):
        c = self._consent(obj)
        return bool(c and c.unsubscribed_at)

    def get_consent_source(self, obj):
        c = self._consent(obj)
        return c.source if c else ""


class ConsentSerializer(serializers.Serializer):
    email_promo = serializers.BooleanField()
    sms_promo = serializers.BooleanField()
    source = serializers.CharField(max_length=200, allow_blank=True, required=False, default="")

    def validate(self, attrs):
        if (attrs["email_promo"] or attrs["sms_promo"]) and not attrs["source"].strip():
            raise serializers.ValidationError({"source": "Informe de onde veio a autorização (ex.: formulário do site, contrato)."})
        return attrs


class BulkConsentSerializer(ConsentSerializer):
    contacts = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=1000)
