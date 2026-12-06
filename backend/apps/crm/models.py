from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TenantModel


class Kind(models.TextChoices):
    LEAD = "lead", "Potencial cliente"
    CUSTOMER = "customer", "Cliente"


class Stage(models.TextChoices):
    NEW = "new", "Novo contato"
    FIRST_CONTACT = "first_contact", "Primeiro atendimento"
    NEGOTIATING = "negotiating", "Em negociação"
    PROPOSAL_SENT = "proposal_sent", "Proposta enviada"
    WON = "won", "Venda concluída"
    LOST = "lost", "Perdido"


class Origin(models.TextChoices):
    WEBSITE = "website", "Site"
    WHATSAPP = "whatsapp", "WhatsApp"
    REFERRAL = "referral", "Indicação"
    SOCIAL = "social", "Redes sociais"
    PHONE = "phone", "Telefone"
    EVENT = "event", "Evento"
    OTHER = "other", "Outro"


class Contact(TenantModel):
    """Cliente ou potencial cliente. A etapa comercial (`stage`) alimenta o quadro Kanban."""

    name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.LEAD)
    origin = models.CharField(max_length=20, choices=Origin.choices, default=Origin.OTHER)
    stage = models.CharField(max_length=20, choices=Stage.choices, default=Stage.NEW)
    deal_value = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    responsible = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="contacts"
    )
    notes = models.TextField(blank=True)
    lost_reason = models.CharField(max_length=255, blank=True)
    stage_changed_at = models.DateTimeField(default=timezone.now)
    # Só é preenchido quando uma venda é concluída pelo funil; é a base de "vendas" e "receita".
    won_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company", "stage"]),
            models.Index(fields=["company", "created_at"]),
            models.Index(fields=["company", "won_at"]),
        ]

    def __str__(self):
        return self.name

    def move_to(self, stage, lost_reason=""):
        now = timezone.now()
        self.stage = stage
        self.stage_changed_at = now
        self.lost_reason = lost_reason if stage == Stage.LOST else ""
        if stage == Stage.WON:
            self.kind = Kind.CUSTOMER
            self.won_at = self.won_at or now
        else:
            self.won_at = None
        self.save()


class InteractionType(models.TextChoices):
    NOTE = "note", "Anotação"
    CALL = "call", "Ligação"
    EMAIL = "email", "E-mail"
    MEETING = "meeting", "Reunião"
    WHATSAPP = "whatsapp", "WhatsApp"
    OTHER = "other", "Outro"


class Interaction(TenantModel):
    """Histórico de interações com um contato. Imutável: só criação, leitura e exclusão por gerente."""

    contact = models.ForeignKey(Contact, on_delete=models.CASCADE, related_name="interactions")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="interactions"
    )
    type = models.CharField(max_length=20, choices=InteractionType.choices, default=InteractionType.NOTE)
    content = models.TextField()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["company", "created_at"])]


class FollowUpTask(TenantModel):
    contact = models.ForeignKey(Contact, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=200)
    due_date = models.DateField(null=True, blank=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="follow_up_tasks"
    )
    done = models.BooleanField(default=False)
    done_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["done", "due_date", "-created_at"]
