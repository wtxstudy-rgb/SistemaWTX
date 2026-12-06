from django.db import models
from django.utils import timezone


class Plan(models.Model):
    """Plano comercial. Preços e limites são configuráveis pelo administrador da WTX."""

    code = models.SlugField(unique=True)
    name = models.CharField(max_length=100)
    price_monthly = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_users = models.PositiveIntegerField(default=3)
    ai_monthly_token_limit = models.PositiveBigIntegerField(default=0, help_text="0 = sem acesso à IA.")
    features = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["price_monthly"]

    def __str__(self):
        return self.name


class SubscriptionStatus(models.TextChoices):
    TRIALING = "trialing", "Em teste"
    ACTIVE = "active", "Ativa"
    PAST_DUE = "past_due", "Pagamento pendente"
    CANCELED = "canceled", "Cancelada"


class Subscription(models.Model):
    company = models.OneToOneField("accounts.Company", on_delete=models.CASCADE, related_name="subscription")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="subscriptions")
    status = models.CharField(max_length=20, choices=SubscriptionStatus.choices, default=SubscriptionStatus.TRIALING)
    current_period_start = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    # IDs persistidos usados para correlacionar eventos de provedores; nunca confiar no company_id recebido.
    external_customer_id = models.CharField(max_length=100, blank=True, db_index=True)
    external_subscription_id = models.CharField(max_length=100, blank=True, db_index=True)
    # Plano escolhido no checkout; só vira `plan` depois que o provedor confirma a assinatura (e o valor confere).
    pending_plan = models.ForeignKey(Plan, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.company} → {self.plan} ({self.status})"

    @property
    def is_valid(self):
        if self.status not in (SubscriptionStatus.TRIALING, SubscriptionStatus.ACTIVE):
            return False
        return self.current_period_end is None or self.current_period_end >= timezone.now()


class BillingEvent(models.Model):
    """Envelope de evento de provedor, unique por provedor/event ID para idempotência."""
    provider = models.CharField(max_length=40)
    event_id = models.CharField(max_length=200)
    event_type = models.CharField(max_length=100)
    subscription = models.ForeignKey(Subscription, null=True, blank=True, on_delete=models.SET_NULL, related_name="billing_events")
    payload = models.JSONField(default=dict, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("provider", "event_id"), name="billing_event_provider_id_uniq")]
        ordering = ["-created_at"]


class BillingAuditLog(models.Model):
    subscription = models.ForeignKey(Subscription, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_logs")
    company = models.ForeignKey("accounts.Company", null=True, blank=True, on_delete=models.SET_NULL, related_name="billing_audit_logs")
    actor = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100)
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
