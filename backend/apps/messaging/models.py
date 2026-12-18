from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel


class Channel(models.TextChoices):
    EMAIL = "email", "E-mail"
    SMS = "sms", "SMS"


class Kind(models.TextChoices):
    TRANSACTIONAL = "transactional", "Aviso ao cliente"
    ALERT = "alert", "Alerta"
    PROMO = "promo", "Promoção"


class ContactConsent(TenantModel):
    """Permissão de cada contato do CRM para receber promoções. Sem registro = não autorizou (LGPD)."""

    contact = models.OneToOneField("crm.Contact", on_delete=models.CASCADE, related_name="messaging_consent")
    email_promo = models.BooleanField(default=False)
    sms_promo = models.BooleanField(default=False)
    source = models.CharField(max_length=200, blank=True, help_text="De onde veio a autorização (formulário, evento, contrato...).")
    consented_at = models.DateTimeField(null=True, blank=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)

    def allows(self, channel: str) -> bool:
        if self.unsubscribed_at:
            return False
        return self.email_promo if channel == Channel.EMAIL else self.sms_promo


class MessageTemplate(TenantModel):
    name = models.CharField(max_length=120)
    channel = models.CharField(max_length=10, choices=Channel.choices)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    html_body = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["company", "name"], name="msg_template_unique_name")]

    def __str__(self):
        return f"{self.name} ({self.get_channel_display()})"


class Campaign(TenantModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Rascunho"
        QUEUED = "queued", "Enviada para a fila"

    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=15, choices=[(Kind.PROMO, Kind.PROMO.label), (Kind.ALERT, Kind.ALERT.label)], default=Kind.PROMO)
    template = models.ForeignKey(MessageTemplate, on_delete=models.PROTECT, related_name="campaigns")
    # Público: contatos do CRM. Em branco = todos.
    audience_stage = models.CharField(max_length=20, blank=True)
    audience_kind = models.CharField(max_length=10, blank=True)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    queued_count = models.PositiveIntegerField(default=0)
    skipped_count = models.PositiveIntegerField(default=0)
    queued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class Message(TenantModel):
    """Fila + histórico: cada envio é uma linha."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Na fila"
        SENDING = "sending", "Enviando"
        SENT = "sent", "Enviada"
        FAILED = "failed", "Falhou"
        SKIPPED = "skipped", "Não enviada"

    channel = models.CharField(max_length=10, choices=Channel.choices)
    kind = models.CharField(max_length=15, choices=Kind.choices, default=Kind.TRANSACTIONAL)
    to = models.CharField(max_length=254)
    subject = models.CharField(max_length=200, blank=True)
    body = models.TextField()
    html_body = models.TextField(blank=True)
    contact = models.ForeignKey("crm.Contact", null=True, blank=True, on_delete=models.SET_NULL, related_name="messages")
    campaign = models.ForeignKey(Campaign, null=True, blank=True, on_delete=models.SET_NULL, related_name="messages")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.TextField(blank=True)
    backend = models.CharField(max_length=40, blank=True)
    scheduled_at = models.DateTimeField(default=timezone.now)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "scheduled_at"], name="msg_queue_idx"),
            models.Index(fields=["company", "created_at"], name="msg_company_created_idx"),
            models.Index(fields=["company", "channel", "created_at"], name="msg_company_channel_idx"),
        ]

    def __str__(self):
        return f"{self.channel} → {self.to} [{self.status}]"
