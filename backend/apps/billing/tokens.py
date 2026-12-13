"""Carteira de tokens da WTX: pesos por modelo, débito atômico, renovação, pacotes, alertas e extrato.

Regras (ver PLANOS.md):
- 1 token WTX = 1 token do modelo de referência (US$ 0,50 por milhão, mistura 70% entrada / 30% saída).
- Cada chamada debita `ceil((entrada + saída) × peso do modelo)`.
- Ordem de consumo: plano/teste → pacotes → bônus (dentro de cada grupo, o que vence primeiro).
- A franquia do plano vence no fim do ciclo (30 dias) e não acumula. Pacotes valem `validity_days`.
- A renovação é "preguiçosa": acontece na primeira operação depois do vencimento (não depende de Celery).
- Chamadas com a chave do próprio cliente (`own_key`) não consomem tokens da WTX.
"""
import logging
import math
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import (
    LOT_PRIORITY, LotKind, ModelWeight, Plan, PurchaseStatus, SubscriptionStatus, TokenLot, TokenPackage,
    TokenPurchase, TokenTransaction, TokenWallet, TxKind,
)

log = logging.getLogger(__name__)

CYCLE_DAYS = 30
REFERENCE_USD_PER_MTOK = Decimal("0.50")
FALLBACK_WEIGHT = Decimal("4")
BONUS_PERCENT = 10
BONUS_LOW_BALANCE = Decimal("0.20")
AVG_REPLY_TOKENS = 1500  # resposta típica (entrada + saída) usada nas estimativas de "respostas restantes"

# Pesos padrão por prefixo do ID do modelo (o mais longo vence). Podem ser sobrescritos no banco (`ModelWeight`).
DEFAULT_WEIGHTS = {
    "llama-3.1-8b": "0.25",
    "claude-haiku": "0.5",
    "gemini-2.5-flash-lite": "0.5",
    "gemini-2.0-flash": "0.5",
    "gpt-5.4-nano": "1",
    "gpt-4o-mini": "1",
    "mistral-small": "1",
    "llama-3.3-70b": "1.5",
    "gemini-3.1-flash-lite": "1.5",
    "gemini-3.5-flash-lite": "2",
    "gemini-2.5-flash": "2",
    "gpt-4.1-mini": "2",
    "gpt-5.4-mini": "4",
    "mistral-large": "7",
    "gemini-3.8-flash": "7",
    "claude-sonnet": "9",
    "gpt-4.1": "8",
    "gpt-4o": "10",
    "claude-opus": "18",
    "gpt-6.3-astra": "36",
    "claude-fable": "36",
    "wtx-mock": "1",
}
FAMILY_FALLBACKS = {"haiku": "0.5", "sonnet": "9", "opus": "18", "flash-lite": "2", "flash": "4", "mini": "2", "nano": "1"}


# ---------- pesos ----------

def weight_for(provider: str, model: str) -> Decimal:
    row = ModelWeight.objects.filter(provider=provider, model=model).first()
    if row:
        return row.weight
    name = (model or "").lower()
    for prefix in sorted(DEFAULT_WEIGHTS, key=len, reverse=True):
        if name.startswith(prefix):
            return Decimal(DEFAULT_WEIGHTS[prefix])
    if provider == "mock":
        return Decimal("1")
    for family, value in FAMILY_FALLBACKS.items():
        if family in name:
            return Decimal(value)
    return FALLBACK_WEIGHT


def cost_in_tokens(real_tokens: int, weight: Decimal) -> int:
    return max(0, math.ceil(Decimal(real_tokens) * Decimal(weight)))


# ---------- carteira ----------

def get_wallet(company) -> TokenWallet:
    wallet, _ = TokenWallet.objects.get_or_create(company=company)
    return wallet


def _cycle_key(subscription):
    if subscription is None or not subscription.is_valid:
        return "none", None
    kind = "trial" if subscription.status == SubscriptionStatus.TRIALING else "paid"
    return f"{subscription.plan_id}:{kind}", kind


def _balance(wallet, now, kinds=None) -> int:
    qs = wallet.lots.filter(remaining__gt=0, expires_at__gt=now)
    if kinds:
        qs = qs.filter(kind__in=kinds)
    return sum(qs.values_list("remaining", flat=True))


def _tx(wallet, kind, amount, now, **extra):
    return TokenTransaction.objects.create(wallet=wallet, kind=kind, amount=amount, balance_after=_balance(wallet, now), **extra)


def _grant_lot(wallet, kind, amount, expires_at, now, *, package=None, description="", actor=None, metadata=None):
    lot = TokenLot.objects.create(wallet=wallet, kind=kind, initial=amount, remaining=amount, expires_at=expires_at, package=package)
    _tx(wallet, TxKind.GRANT, amount, now, lot_kind=kind, description=description[:200], actor=actor, metadata=metadata or {})
    return lot


def _expire_lots(wallet, now, kinds=None, *, force=False):
    qs = wallet.lots.select_for_update().filter(remaining__gt=0)
    qs = qs.filter(kind__in=kinds) if kinds else qs
    if not force:
        qs = qs.filter(expires_at__lte=now)
    for lot in qs:
        left = lot.remaining
        TokenLot.objects.filter(pk=lot.pk).update(remaining=0)
        _tx(wallet, TxKind.EXPIRE, -left, now, lot_kind=lot.kind, description="Tokens vencidos" if not force else "Troca de plano/ciclo")


def _sync_locked(wallet, company, now):
    """Renova o ciclo quando o plano/estado mudou ou venceu. Chamar com a carteira travada."""
    from .models import Subscription

    subscription = Subscription.objects.select_related("plan").filter(company=company).first()
    key, kind = _cycle_key(subscription)
    _expire_lots(wallet, now)  # lotes vencidos (pacotes e planos)
    if key == wallet.cycle_key and wallet.cycle_end and now < wallet.cycle_end:
        return subscription
    _expire_lots(wallet, now, kinds=[LotKind.PLAN, LotKind.TRIAL], force=True)
    wallet.cycle_key, wallet.cycle_start, wallet.cycle_end = key, now, now + timedelta(days=CYCLE_DAYS)
    wallet.cycle_allotment, wallet.alert80_sent, wallet.alert100_sent = 0, False, False
    if subscription is not None and kind:
        plan = subscription.plan
        amount = plan.trial_tokens if kind == "trial" else plan.ai_monthly_token_limit
        expires = wallet.cycle_end
        if subscription.current_period_end and kind == "trial":
            expires = min(expires, subscription.current_period_end)
        if amount > 0:
            _grant_lot(wallet, LotKind.TRIAL if kind == "trial" else LotKind.PLAN, amount, expires, now,
                       description=f"Franquia {'de teste' if kind == 'trial' else 'mensal'} — {plan.name}")
            wallet.cycle_allotment = amount
    wallet.save()
    return subscription


def _locked_wallet(company):
    get_wallet(company)
    return TokenWallet.objects.select_for_update().get(company=company)


def sync(company) -> TokenWallet:
    with transaction.atomic():
        wallet = _locked_wallet(company)
        _sync_locked(wallet, company, timezone.now())
    return wallet


def balance(company) -> int:
    wallet = sync(company)
    return _balance(wallet, timezone.now())


def can_use_platform(company) -> bool:
    return balance(company) > 0


# ---------- débito ----------

def debit_for_run(run):
    """Debita a carteira pelo uso real de uma chamada. Idempotente por `run.id`. Devolve a transação ou None."""
    if run.own_key:
        return None
    real = (run.input_tokens or 0) + (run.output_tokens or 0)
    if real <= 0:
        return None
    now = timezone.now()
    company = run.company
    weight = weight_for(run.provider, run.model)
    amount = cost_in_tokens(real, weight)
    if amount <= 0:
        return None
    with transaction.atomic():
        wallet = _locked_wallet(company)
        _sync_locked(wallet, company, now)
        if TokenTransaction.objects.filter(run_id=run.pk, kind=TxKind.DEBIT).exists():
            return None
        remaining, breakdown, last_kind = amount, [], ""
        lots = sorted(wallet.lots.select_for_update().filter(remaining__gt=0, expires_at__gt=now),
                      key=lambda x: (LOT_PRIORITY.get(x.kind, 1), x.expires_at, x.id))
        for lot in lots:
            take = min(lot.remaining, remaining)
            if take <= 0:
                continue
            TokenLot.objects.filter(pk=lot.pk).update(remaining=lot.remaining - take)
            breakdown.append({"lot": lot.id, "kind": lot.kind, "tokens": take})
            last_kind = lot.kind
            remaining -= take
            if remaining == 0:
                break
        try:
            with transaction.atomic():
                tx = _tx(wallet, TxKind.DEBIT, -(amount - remaining), now, lot_kind=last_kind, run_id=run.pk,
                         provider=run.provider, model=run.model, weight=weight, real_tokens=real,
                         description="Uso de IA", metadata={"lots": breakdown, "uncovered": remaining})
        except IntegrityError:
            return None
        _check_alerts(wallet, company, now)
    return tx


# ---------- alertas ----------

def _check_alerts(wallet, company, now):
    if wallet.cycle_allotment <= 0:
        return
    left = _balance(wallet, now, kinds=[LotKind.PLAN, LotKind.TRIAL])
    used_ratio = 1 - Decimal(left) / Decimal(wallet.cycle_allotment)
    changed = []
    if used_ratio >= Decimal("0.8") and not wallet.alert80_sent:
        wallet.alert80_sent = True
        changed.append("alert80_sent")
        _notify(company, "Você usou 80% dos tokens do mês",
                "Sua empresa já usou 80% da franquia de tokens de IA deste ciclo. Para não ficar sem IA, veja os pacotes extras ou o upgrade de plano na página de planos.")
    if left <= 0 and not wallet.alert100_sent:
        wallet.alert100_sent = True
        changed.append("alert100_sent")
        _notify(company, "Os tokens do plano acabaram",
                "A franquia de tokens de IA do ciclo foi totalmente usada. A IA da WTX fica pausada até a renovação, a compra de um pacote ou o upgrade de plano.")
    if changed:
        wallet.save(update_fields=changed)


def _notify(company, subject, body):
    from apps.accounts.models import User

    emails = list(User.objects.filter(company=company, role="admin", is_active=True).exclude(email="").values_list("email", flat=True))
    if not emails:
        return

    def send():
        try:
            send_mail(subject, body, getattr(settings, "DEFAULT_FROM_EMAIL", None), emails, fail_silently=True)
        except Exception:  # e-mail nunca pode derrubar o uso de IA
            log.exception("falha ao enviar alerta de tokens")

    transaction.on_commit(send)


# ---------- créditos, estornos e ajustes ----------

def grant_pack(company, package: TokenPackage, *, actor=None, description=None, purchase=None):
    now = timezone.now()
    with transaction.atomic():
        wallet = _locked_wallet(company)
        _sync_locked(wallet, company, now)
        lot = _grant_lot(wallet, LotKind.PACK, package.tokens, now + timedelta(days=package.validity_days), now, package=package,
                         description=description or f"Pacote {package.name}", actor=actor,
                         metadata={"purchase_id": purchase.pk} if purchase else {})
        # bônus de 10% em pacote grande quando o saldo estava baixo (uma vez por ciclo)
        cycle_id = wallet.cycle_start.date().isoformat() if wallet.cycle_start else ""
        if package.tokens >= 20_000_000 and wallet.cycle_allotment and wallet.bonus_used_cycle != cycle_id:
            plan_left = _balance(wallet, now, kinds=[LotKind.PLAN, LotKind.TRIAL])
            if Decimal(plan_left) < Decimal(wallet.cycle_allotment) * BONUS_LOW_BALANCE:
                bonus = package.tokens * BONUS_PERCENT // 100
                _grant_lot(wallet, LotKind.BONUS, bonus, now + timedelta(days=package.validity_days), now,
                           description=f"Bônus de {BONUS_PERCENT}% — pacote {package.name}")
                wallet.bonus_used_cycle = cycle_id
                wallet.save(update_fields=["bonus_used_cycle"])
    return lot


def adjust(company, amount: int, reason: str, *, actor, validity_days=90):
    """Crédito (positivo) ou estorno/débito manual (negativo) feito pelo super admin. Sempre vira linha no extrato."""
    if amount == 0:
        raise ValueError("Informe uma quantidade diferente de zero.")
    now = timezone.now()
    with transaction.atomic():
        wallet = _locked_wallet(company)
        _sync_locked(wallet, company, now)
        if amount > 0:
            _grant_lot(wallet, LotKind.ADJUST, amount, now + timedelta(days=validity_days), now,
                       description=f"Ajuste: {reason}"[:200], actor=actor)
            return
        remaining = -amount
        for lot in sorted(wallet.lots.select_for_update().filter(remaining__gt=0, expires_at__gt=now),
                          key=lambda x: (LOT_PRIORITY.get(x.kind, 1), x.expires_at, x.id)):
            take = min(lot.remaining, remaining)
            TokenLot.objects.filter(pk=lot.pk).update(remaining=lot.remaining - take)
            remaining -= take
            if remaining == 0:
                break
        _tx(wallet, TxKind.ADJUST, amount + remaining, now, description=f"Ajuste: {reason}"[:200], actor=actor)


# ---------- compras ----------

def create_purchase(company, package: TokenPackage, user) -> TokenPurchase:
    return TokenPurchase.objects.create(company=company, package=package, tokens=package.tokens, price=package.price, created_by=user)


def confirm_purchase(purchase_id, *, paid_amount=None, external_id="") -> bool:
    """Marca como pago e credita o pacote. Idempotente. Se `paid_amount` vier, precisa bater com o preço."""
    with transaction.atomic():
        purchase = TokenPurchase.objects.select_for_update().select_related("package", "company").get(pk=purchase_id)
        if purchase.status == PurchaseStatus.PAID:
            return False
        if paid_amount is not None and Decimal(str(paid_amount)) != purchase.price:
            raise ValueError("O valor pago não confere com o preço do pacote.")
        purchase.status, purchase.paid_at = PurchaseStatus.PAID, timezone.now()
        if external_id:
            purchase.external_id = str(external_id)[:100]
        purchase.save(update_fields=["status", "paid_at", "external_id"])
        grant_pack(purchase.company, purchase.package, description=f"Pacote {purchase.package.name} (compra #{purchase.pk})", purchase=purchase)
    return True


# ---------- leitura (API) ----------

def can_buy_packages(company) -> bool:
    from apps.ai.services import is_paying

    return is_paying(company)


def summary(company) -> dict:
    wallet = sync(company)
    now = timezone.now()
    lots = list(wallet.lots.filter(remaining__gt=0, expires_at__gt=now).order_by("expires_at"))
    total = sum(x.remaining for x in lots)
    plan_left = sum(x.remaining for x in lots if x.kind in (LotKind.PLAN, LotKind.TRIAL))
    allot = wallet.cycle_allotment
    pct = 0 if allot <= 0 else max(0, min(100, round((1 - plan_left / allot) * 100)))
    level = "exhausted" if total <= 0 else ("warning" if allot and pct >= 80 else "ok")
    return {
        "balance": total,
        "plan_balance": plan_left,
        "pack_balance": sum(x.remaining for x in lots if x.kind not in (LotKind.PLAN, LotKind.TRIAL)),
        "cycle_allotment": allot,
        "used_percent": pct,
        "cycle_start": wallet.cycle_start,
        "cycle_end": wallet.cycle_end,
        "level": level,
        "estimated_replies": total // AVG_REPLY_TOKENS if total else 0,
        "lots": [{"kind": x.kind, "remaining": x.remaining, "initial": x.initial, "expires_at": x.expires_at} for x in lots],
        "can_buy": can_buy_packages(company),
    }


def weights_table() -> list[dict]:
    rows = {}
    for prefix, w in DEFAULT_WEIGHTS.items():
        if prefix != "wtx-mock":
            rows[prefix] = {"model": prefix, "weight": str(Decimal(w).normalize()), "custom": False}
    for row in ModelWeight.objects.all():
        rows[row.model] = {"model": row.model, "weight": str(row.weight.normalize()), "custom": True}
    return sorted(rows.values(), key=lambda r: (Decimal(r["weight"]), r["model"]))


# ---------- catálogo padrão (idempotente) ----------

PLAN_CATALOG = {
    "starter": dict(name="WTX Starter", price_monthly=149, price_yearly=1428, max_users=3, ai_monthly_token_limit=1_000_000, trial_tokens=100_000,
                    max_model_weight=2, max_agents=1, max_contacts=1000, max_rag_mb=100, max_integrations=1, max_sites=0, rate_limit_per_minute=20),
    "professional": dict(name="WTX Professional", price_monthly=449, price_yearly=4308, max_users=15, ai_monthly_token_limit=6_000_000, trial_tokens=300_000,
                         max_model_weight=9, max_agents=5, max_contacts=10_000, max_rag_mb=2048, max_integrations=5, max_sites=1, rate_limit_per_minute=60),
    "enterprise": dict(name="WTX Enterprise", price_monthly=1499, price_yearly=14388, max_users=200, ai_monthly_token_limit=30_000_000, trial_tokens=500_000,
                       max_model_weight=999, max_agents=25, max_contacts=100_000, max_rag_mb=20_480, max_integrations=0, max_sites=5, rate_limit_per_minute=200),
}
PACKAGE_CATALOG = [
    ("pequeno", "Pacote Pequeno", 1_000_000, "14.90"),
    ("medio", "Pacote Médio", 5_000_000, "59.00"),
    ("grande", "Pacote Grande", 20_000_000, "199.00"),
]


def seed_catalog(*, overwrite_plans=False):
    """Cria planos, pacotes e pesos padrão. Só altera planos existentes com `overwrite_plans=True`."""
    from .services import DEFAULT_PLANS, ensure_default_plans

    ensure_default_plans()
    for code, values in PLAN_CATALOG.items():
        plan = Plan.objects.get(code=code)
        if overwrite_plans or plan.price_monthly == 0:
            for k, v in values.items():
                setattr(plan, k, v)
            plan.save()
    for code, name, tokens, price in PACKAGE_CATALOG:
        TokenPackage.objects.get_or_create(code=code, defaults={"name": name, "tokens": tokens, "price": Decimal(price), "validity_days": 90})
    return len(DEFAULT_PLANS)


class CouponError(Exception):
    pass


def redeem_coupon(company, user, code: str) -> int:
    """Resgata um cupom de tokens de bônus (uma vez por empresa). Devolve a quantidade creditada."""
    from .models import Coupon, CouponRedemption

    code = (code or "").strip().upper()[:40]
    now = timezone.now()
    with transaction.atomic():
        coupon = Coupon.objects.select_for_update().filter(code=code, is_active=True).first()
        # mesma mensagem para código inexistente, vencido ou esgotado: não revela quais códigos existem
        if coupon and CouponRedemption.objects.filter(coupon=coupon, company=company).exists():
            raise CouponError("Sua empresa já usou este cupom.")
        if not coupon or (coupon.valid_until and coupon.valid_until < now) or coupon.redemptions >= coupon.max_redemptions:
            raise CouponError("Cupom inválido ou expirado.")
        if not getattr(company, "subscription", None) or not company.subscription.is_valid:
            raise CouponError("A empresa precisa de um plano ativo ou período de teste para resgatar cupons.")
        wallet = _locked_wallet(company)
        _sync_locked(wallet, company, now)
        CouponRedemption.objects.create(coupon=coupon, company=company, user=user)
        coupon.redemptions += 1
        coupon.save(update_fields=["redemptions"])
        _grant_lot(wallet, LotKind.BONUS, coupon.tokens, now + timedelta(days=coupon.validity_days), now,
                   description=f"Cupom {coupon.code}", actor=user, metadata={"coupon": coupon.code})
    return coupon.tokens
