from django.db import models
from django.utils import timezone


class Plan(models.Model):
    """Plano comercial. Preços e limites são configuráveis pelo administrador da WTX."""

    code = models.SlugField(unique=True)
    name = models.CharField(max_length=100)
    price_monthly = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_users = models.PositiveIntegerField(default=3)
    price_yearly = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Valor cobrado por ano (0 = sem plano anual).")
    ai_monthly_token_limit = models.PositiveBigIntegerField(default=0, help_text="Tokens WTX incluídos por mês. 0 = sem acesso à IA.")
    trial_tokens = models.PositiveBigIntegerField(default=0, help_text="Tokens de boas-vindas durante o período de teste.")
    max_model_weight = models.DecimalField(max_digits=6, decimal_places=2, default=2, help_text="Peso máximo de modelo da IA da WTX liberado neste plano.")
    max_agents = models.PositiveIntegerField(default=1)
    max_contacts = models.PositiveIntegerField(default=1000)
    max_rag_mb = models.PositiveIntegerField(default=100)
    max_integrations = models.PositiveIntegerField(default=1, help_text="0 = ilimitadas.")
    max_sites = models.PositiveIntegerField(default=0)
    rate_limit_per_minute = models.PositiveIntegerField(default=20, help_text="Chamadas de IA por minuto por empresa.")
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
    billing_cycle = models.CharField(max_length=10, default="monthly", choices=[("monthly", "Mensal"), ("yearly", "Anual")])
    pending_cycle = models.CharField(max_length=10, default="monthly", choices=[("monthly", "Mensal"), ("yearly", "Anual")])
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


class ModelWeight(models.Model):
    """Peso de gasto de tokens por modelo (1 = modelo de referência de US$ 0,50 por milhão de tokens)."""

    provider = models.CharField(max_length=20)
    model = models.CharField(max_length=100)
    weight = models.DecimalField(max_digits=6, decimal_places=2)
    note = models.CharField(max_length=200, blank=True, help_text="Fonte do preço e data da conferência.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("provider", "model"), name="model_weight_provider_model_uniq")]
        ordering = ["provider", "model"]

    def __str__(self):
        return f"{self.provider}/{self.model} ×{self.weight}"


class TokenPackage(models.Model):
    code = models.SlugField(unique=True)
    name = models.CharField(max_length=100)
    tokens = models.PositiveBigIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    validity_days = models.PositiveIntegerField(default=90)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["tokens"]

    def __str__(self):
        return self.name


class TokenWallet(models.Model):
    """Carteira de tokens da empresa. O saldo é a soma dos lotes válidos; o extrato é `TokenTransaction`."""

    company = models.OneToOneField("accounts.Company", on_delete=models.CASCADE, related_name="token_wallet")
    cycle_key = models.CharField(max_length=60, blank=True)
    cycle_start = models.DateTimeField(null=True, blank=True)
    cycle_end = models.DateTimeField(null=True, blank=True)
    cycle_allotment = models.PositiveBigIntegerField(default=0)
    alert80_sent = models.BooleanField(default=False)
    alert100_sent = models.BooleanField(default=False)
    bonus_used_cycle = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Carteira de {self.company}"


class LotKind(models.TextChoices):
    PLAN = "plan", "Plano"
    TRIAL = "trial", "Teste"
    PACK = "pack", "Pacote"
    BONUS = "bonus", "Bônus"
    ADJUST = "adjust", "Ajuste"


LOT_PRIORITY = {LotKind.PLAN: 0, LotKind.TRIAL: 0, LotKind.PACK: 1, LotKind.ADJUST: 1, LotKind.BONUS: 2}


class TokenLot(models.Model):
    wallet = models.ForeignKey(TokenWallet, on_delete=models.CASCADE, related_name="lots")
    kind = models.CharField(max_length=10, choices=LotKind.choices)
    initial = models.PositiveBigIntegerField()
    remaining = models.PositiveBigIntegerField()
    expires_at = models.DateTimeField()
    package = models.ForeignKey(TokenPackage, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["expires_at", "id"]
        indexes = [models.Index(fields=["wallet", "remaining", "expires_at"])]
        constraints = [models.CheckConstraint(condition=models.Q(remaining__lte=models.F("initial")), name="token_lot_remaining_lte_initial")]


class TxKind(models.TextChoices):
    GRANT = "grant", "Crédito"
    DEBIT = "debit", "Uso"
    EXPIRE = "expire", "Expiração"
    REFUND = "refund", "Estorno"
    ADJUST = "adjust", "Ajuste"


class _ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise TypeError("O extrato de tokens é imutável.")

    def delete(self):
        raise TypeError("O extrato de tokens é imutável.")


class TokenTransaction(models.Model):
    """Extrato imutável: cada crédito, uso, expiração ou estorno vira uma linha que nunca é alterada."""

    wallet = models.ForeignKey(TokenWallet, on_delete=models.PROTECT, related_name="transactions")
    kind = models.CharField(max_length=10, choices=TxKind.choices)
    amount = models.BigIntegerField(help_text="Positivo = entrada, negativo = saída.")
    balance_after = models.BigIntegerField()
    lot_kind = models.CharField(max_length=10, blank=True)
    run_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    provider = models.CharField(max_length=20, blank=True)
    model = models.CharField(max_length=100, blank=True)
    weight = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    real_tokens = models.PositiveIntegerField(null=True, blank=True)
    description = models.CharField(max_length=200, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    actor = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = _ImmutableQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["wallet", "-created_at"])]
        constraints = [
            models.UniqueConstraint(fields=("run_id",), condition=models.Q(kind="debit"), name="token_tx_one_debit_per_run"),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise TypeError("O extrato de tokens é imutável.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("O extrato de tokens é imutável.")


class PurchaseStatus(models.TextChoices):
    PENDING = "pending", "Aguardando pagamento"
    PAID = "paid", "Pago"
    CANCELED = "canceled", "Cancelado"


class TokenPurchase(models.Model):
    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="token_purchases")
    package = models.ForeignKey(TokenPackage, on_delete=models.PROTECT, related_name="purchases")
    tokens = models.PositiveBigIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=10, choices=PurchaseStatus.choices, default=PurchaseStatus.PENDING)
    external_id = models.CharField(max_length=100, blank=True, db_index=True)
    created_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class PlatformGoal(models.Model):
    """Meta de negócio da plataforma, definida pelo super admin."""

    metric = models.CharField(max_length=30, choices=[("mrr", "MRR"), ("paying_customers", "Clientes pagantes"), ("new_customers_30d", "Novos clientes em 30 dias")], unique=True)
    target = models.DecimalField(max_digits=12, decimal_places=2)
    updated_at = models.DateTimeField(auto_now=True)


class Coupon(models.Model):
    """Cupom de tokens de bônus (não altera o valor cobrado). Criado pelo super admin no Django Admin."""

    code = models.CharField(max_length=40, unique=True, help_text="Salvo em maiúsculas.")
    tokens = models.PositiveBigIntegerField()
    validity_days = models.PositiveIntegerField(default=90, help_text="Validade dos tokens depois de resgatados.")
    max_redemptions = models.PositiveIntegerField(default=1)
    redemptions = models.PositiveIntegerField(default=0, editable=False)
    valid_until = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


class CouponRedemption(models.Model):
    coupon = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name="uses")
    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="coupon_redemptions")
    user = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("coupon", "company"), name="coupon_once_per_company")]
