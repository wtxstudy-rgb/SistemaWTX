import hashlib
import hmac
import os
import time
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import BillingAuditLog, BillingEvent, Plan, Subscription, SubscriptionStatus

TRIAL_DAYS = 14
EVENT_TOLERANCE_SECONDS = 300
ALLOWED_TRANSITIONS = {
    SubscriptionStatus.TRIALING: {SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE, SubscriptionStatus.CANCELED},
    SubscriptionStatus.ACTIVE: {SubscriptionStatus.PAST_DUE, SubscriptionStatus.CANCELED},
    SubscriptionStatus.PAST_DUE: {SubscriptionStatus.ACTIVE, SubscriptionStatus.CANCELED},
    SubscriptionStatus.CANCELED: set(),
}
DEFAULT_PLANS = [
    {"code": "starter", "name": "WTX Starter", "price_monthly": 0, "max_users": 3, "ai_monthly_token_limit": 200_000, "features": {"dashboard": True, "crm_basic": True, "customers": True}},
    {"code": "professional", "name": "WTX Professional", "price_monthly": 0, "max_users": 15, "ai_monthly_token_limit": 2_000_000, "features": {"dashboard": True, "crm_basic": True, "crm_advanced": True, "customers": True, "support": True, "scheduling": True, "automations": True, "knowledge": True, "bi": True, "sites": True, "messaging": True}},
    {"code": "enterprise", "name": "WTX Enterprise", "price_monthly": 0, "max_users": 200, "ai_monthly_token_limit": 20_000_000, "features": {"dashboard": True, "crm_basic": True, "crm_advanced": True, "customers": True, "support": True, "scheduling": True, "automations": True, "knowledge": True, "bi": True, "sites": True, "multi_agent": True, "custom_integrations": True, "messaging": True, "messaging_sms": True}},
]


def ensure_default_plans():
    from .tokens import PLAN_CATALOG

    # Caminho comum (planos já existem): uma consulta só, em vez de uma por plano. Chamada a cada cadastro de empresa.
    existing = set(Plan.objects.filter(code__in=[d["code"] for d in DEFAULT_PLANS]).values_list("code", flat=True))
    for data in DEFAULT_PLANS:
        if data["code"] in existing:
            continue
        values = {k: v for k, v in PLAN_CATALOG.get(data["code"], {}).items() if k != "name"}
        Plan.objects.get_or_create(code=data["code"], defaults={**data, **values})
    from .models import TokenPackage

    if not TokenPackage.objects.exists():
        from .tokens import PACKAGE_CATALOG

        for code, name, tokens, price in PACKAGE_CATALOG:
            TokenPackage.objects.get_or_create(code=code, defaults={"name": name, "tokens": tokens, "price": price, "validity_days": 90})


def start_trial(company):
    ensure_default_plans()
    plan = Plan.objects.get(code="starter")
    now = timezone.now()
    return Subscription.objects.get_or_create(company=company, defaults={"plan": plan, "status": SubscriptionStatus.TRIALING, "current_period_start": now, "current_period_end": now + timedelta(days=TRIAL_DAYS)})[0]


def ensure_seat_available(company):
    # Serialize seat checks per tenant; callers creating/reactivating a user keep this lock
    # until their outer transaction commits.
    with transaction.atomic():
        tenant = type(company).objects.select_for_update().get(pk=company.pk)
        subscription = Subscription.objects.select_for_update().select_related("plan").filter(company=tenant).first()
        if subscription is None:
            subscription = start_trial(tenant)
            subscription = Subscription.objects.select_for_update().select_related("plan").get(pk=subscription.pk)
        active = tenant.users.filter(is_active=True).count()
        if active >= subscription.plan.max_users:
            raise ValidationError(f"O plano {subscription.plan.name} permite até {subscription.plan.max_users} usuários ativos.")


def payment_provider_enabled():
    return bool(os.environ.get("BILLING_WEBHOOK_SECRET", "").strip())


def verify_webhook_signature(raw_body, signature_header, secret=None, now=None):
    """Formato provider-neutral: t=<unix>,v1=<hex HMAC-SHA256 de '<t>.<raw_body>'."""
    secret = secret if secret is not None else os.environ.get("BILLING_WEBHOOK_SECRET", "")
    if not secret or not signature_header:
        return False
    parts = {}
    for item in signature_header.split(","):
        if "=" in item:
            key, value = item.strip().split("=", 1)
            parts.setdefault(key, []).append(value)
    try:
        timestamp = int(parts["t"][0])
    except (KeyError, IndexError, ValueError):
        return False
    now = int(time.time() if now is None else now)
    if abs(now - timestamp) > EVENT_TOLERANCE_SECONDS:
        return False
    expected = hmac.new(secret.encode(), str(timestamp).encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, sig) for sig in parts.get("v1", []))


def transition_subscription(subscription, target_status, *, actor=None, source="admin", metadata=None, period_start=None, period_end=None):
    if target_status not in SubscriptionStatus.values:
        raise ValidationError({"status": "Status inválido."})
    old = subscription.status
    if target_status != old and target_status not in ALLOWED_TRANSITIONS.get(old, set()):
        raise ValidationError({"status": f"Transição não permitida: {old} → {target_status}."})
    subscription.status = target_status
    fields = ["status", "updated_at"]
    if period_start is not None:
        subscription.current_period_start = period_start
        fields.append("current_period_start")
    if period_end is not None:
        subscription.current_period_end = period_end
        fields.append("current_period_end")
    subscription.save(update_fields=fields)
    BillingAuditLog.objects.create(subscription=subscription, company=subscription.company, actor=actor, action=source, from_status=old, to_status=target_status, metadata=metadata or {})
    return subscription


def process_provider_event(event, *, provider="generic"):
    """Processa apenas eventos verificados; tenant é resolvido exclusivamente por IDs persistidos."""
    event_id, event_type = event.get("id"), event.get("type")
    if not isinstance(event_id, str) or not event_id or len(event_id) > 200 or not isinstance(event_type, str):
        raise ValidationError("Envelope de evento inválido.")
    data = event.get("data", {})
    obj = data.get("object", {}) if isinstance(data, dict) else {}
    if not isinstance(obj, dict):
        obj = {}
    customer_id = obj.get("customer")
    external_sub_id = obj.get("id") if event_type.startswith("customer.subscription.") else obj.get("subscription")
    external_sub_id = external_sub_id if isinstance(external_sub_id, str) else None
    subscription = None
    if external_sub_id:
        subscription = Subscription.objects.filter(external_subscription_id=external_sub_id).first()
    if subscription is None and isinstance(customer_id, str) and customer_id:
        subscription = Subscription.objects.filter(external_customer_id=customer_id).first()
    with transaction.atomic():
        try:
            # Savepoint isolado: IntegrityError por evento repetido não quebra a transação externa.
            with transaction.atomic():
                safe_object = {
                    key: value for key, value in obj.items()
                    if key in {"id", "customer", "subscription", "status", "current_period_start", "current_period_end"}
                    and isinstance(value, (str, int, float, bool, type(None)))
                }
                safe_payload = {"id": event_id, "type": event_type, "object": safe_object}
                record = BillingEvent.objects.create(provider=provider, event_id=event_id, event_type=event_type, subscription=subscription, payload=safe_payload)
        except IntegrityError:
            return {"received": True, "duplicate": True}
        if subscription:
            locked = Subscription.objects.select_for_update().get(pk=subscription.pk)
            mapping = {"customer.subscription.created": SubscriptionStatus.ACTIVE, "customer.subscription.updated": SubscriptionStatus.ACTIVE, "customer.subscription.deleted": SubscriptionStatus.CANCELED, "invoice.payment_failed": SubscriptionStatus.PAST_DUE, "invoice.payment_succeeded": SubscriptionStatus.ACTIVE}
            target = mapping.get(event_type)
            if target:
                transition_subscription(locked, target, source=f"webhook:{provider}:{event_type}", metadata={"event_id": event_id})
            record.subscription = locked
        record.processed_at = timezone.now()
        record.save(update_fields=["subscription", "processed_at"])
    return {"received": True, "duplicate": False, "matched": bool(subscription)}
