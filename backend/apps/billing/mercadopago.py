"""Integração com assinaturas do Mercado Pago (API de preapproval).

Princípios:
- O webhook só *avisa*; o estado verdadeiro é sempre buscado na API do Mercado Pago com nosso token.
- A empresa é resolvida pelo ID da assinatura gravado por nós ao criar o checkout, nunca por dados do payload.
- Um plano só é aplicado se o valor autorizado no Mercado Pago for igual ao preço do plano escolhido.
"""
import hashlib
import hmac
import logging
import re
import time
from datetime import timedelta
from decimal import Decimal, InvalidOperation

import httpx
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import BillingAuditLog, BillingEvent, Plan, Subscription, SubscriptionStatus
from .services import transition_subscription

log = logging.getLogger(__name__)
PROVIDER = "mercadopago"
SIGNATURE_TOLERANCE = 600


class MercadoPagoNotConfigured(RuntimeError):
    pass


class MercadoPagoError(RuntimeError):
    """Mensagem segura para exibir (nunca contém o token)."""


def enabled():
    return bool(settings.MERCADOPAGO_ACCESS_TOKEN)


def webhook_enabled():
    return bool(settings.MERCADOPAGO_WEBHOOK_SECRET)


def _call(method, path, json=None):
    if not enabled():
        raise MercadoPagoNotConfigured("Mercado Pago não configurado.")
    try:
        r = httpx.request(
            method, settings.MERCADOPAGO_API_BASE.rstrip("/") + path, json=json, timeout=15,
            headers={"Authorization": f"Bearer {settings.MERCADOPAGO_ACCESS_TOKEN}"},
        )
    except httpx.HTTPError:
        raise MercadoPagoError("Falha de rede ao contatar o Mercado Pago.")
    if r.status_code >= 400:
        try:
            detail = str(r.json().get("message", ""))[:200]
        except ValueError:
            detail = ""
        log.warning("mercadopago %s %s -> %s", method, path.split("?")[0], r.status_code)
        raise MercadoPagoError(f"O Mercado Pago recusou a operação ({r.status_code}). {detail}".strip())
    try:
        return r.json()
    except ValueError:
        raise MercadoPagoError("Resposta inválida do Mercado Pago.")


def plan_amount(plan, cycle):
    return plan.price_yearly if cycle == "yearly" else plan.price_monthly


def create_preapproval(subscription, plan, payer_email, cycle="monthly"):
    yearly = cycle == "yearly"
    body = {
        "reason": f"{plan.name} — {subscription.company.name}"[:200],
        "external_reference": str(subscription.pk),
        "payer_email": payer_email,
        "back_url": settings.BILLING_BACK_URL,
        "status": "pending",
        "auto_recurring": {"frequency": 12 if yearly else 1, "frequency_type": "months", "transaction_amount": float(plan_amount(plan, cycle)), "currency_id": "BRL"},
    }
    if settings.BILLING_NOTIFICATION_URL:
        body["notification_url"] = settings.BILLING_NOTIFICATION_URL
    return _call("POST", "/preapproval", body)


def get_preapproval(pid):
    return _call("GET", f"/preapproval/{_safe_id(pid)}")


def cancel_preapproval(pid):
    return _call("PUT", f"/preapproval/{_safe_id(pid)}", {"status": "cancelled"})


def get_authorized_payment(pid):
    return _call("GET", f"/authorized_payments/{_safe_id(pid)}")


def _safe_id(value):
    value = str(value)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value):
        raise MercadoPagoError("Identificador inválido.")
    return value


def start_checkout(subscription, plan, payer_email, cycle="monthly"):
    """Cria a assinatura pendente no Mercado Pago e devolve a URL de pagamento (init_point)."""
    if cycle not in ("monthly", "yearly"):
        raise MercadoPagoError("Ciclo de cobrança inválido.")
    if plan_amount(plan, cycle) <= 0:
        raise MercadoPagoError("Este plano ainda não tem preço configurado.")
    data = create_preapproval(subscription, plan, payer_email, cycle)
    pid, url = data.get("id"), data.get("init_point")
    if not pid or not url:
        raise MercadoPagoError("Resposta inesperada do Mercado Pago.")
    subscription.external_subscription_id = str(pid)
    subscription.pending_plan = plan
    subscription.pending_cycle = cycle
    subscription.save(update_fields=["external_subscription_id", "pending_plan", "pending_cycle", "updated_at"])
    BillingAuditLog.objects.create(subscription=subscription, company=subscription.company, action="mercadopago:checkout_started",
                                   metadata={"plan": plan.code, "cycle": cycle, "preapproval_id": str(pid)})
    return url


def create_preference(purchase):
    """Checkout Pro de pagamento único para um pacote de tokens. `external_reference` = ID da compra."""
    body = {
        "items": [{"title": f"{purchase.package.name} — WTX", "quantity": 1, "currency_id": "BRL", "unit_price": float(purchase.price)}],
        "external_reference": f"tokens:{purchase.pk}",
        "back_urls": {"success": settings.BILLING_BACK_URL, "failure": settings.BILLING_BACK_URL, "pending": settings.BILLING_BACK_URL},
    }
    if settings.BILLING_NOTIFICATION_URL:
        body["notification_url"] = settings.BILLING_NOTIFICATION_URL
    data = _call("POST", "/checkout/preferences", body)
    url = data.get("init_point")
    if not url:
        raise MercadoPagoError("Resposta inesperada do Mercado Pago.")
    purchase.external_id = str(data.get("id", ""))[:100]
    purchase.save(update_fields=["external_id"])
    return url


def get_payment(pid):
    return _call("GET", f"/v1/payments/{_safe_id(pid)}")


def process_payment(payment_id):
    """Confirma a compra de tokens a partir do estado real do pagamento no Mercado Pago (nunca do payload do webhook)."""
    from .models import TokenPurchase
    from .tokens import confirm_purchase

    payment = get_payment(payment_id)
    ref = str(payment.get("external_reference") or "")
    if payment.get("status") != "approved" or not ref.startswith("tokens:"):
        return {"matched": False}
    try:
        purchase = TokenPurchase.objects.get(pk=int(ref.split(":", 1)[1]))
    except (TokenPurchase.DoesNotExist, ValueError):
        return {"matched": False}
    try:
        credited = confirm_purchase(purchase.pk, paid_amount=payment.get("transaction_amount"), external_id=str(payment_id))
    except ValueError:
        log.warning("mercadopago: valor do pagamento %s não confere com a compra %s", payment_id, purchase.pk)
        return {"matched": False, "amount_mismatch": True}
    return {"matched": True, "credited": credited}


def verify_signature(*, signature, request_id, data_id, now=None):
    """x-signature: 'ts=<n>,v1=<hmac>' sobre 'id:<data.id>;request-id:<x-request-id>;ts:<ts>;' (partes ausentes são omitidas)."""
    secret = settings.MERCADOPAGO_WEBHOOK_SECRET
    if not secret or not signature:
        return False
    parts = dict(p.strip().split("=", 1) for p in signature.split(",") if "=" in p)
    ts, v1 = parts.get("ts", ""), parts.get("v1", "")
    if not ts.isdigit() or not v1:
        return False
    ts_sec = int(ts) / 1000 if int(ts) > 10**12 else int(ts)
    if abs((time.time() if now is None else now) - ts_sec) > SIGNATURE_TOLERANCE:
        return False
    manifest = ""
    if data_id:
        manifest += f"id:{str(data_id).lower()};"
    if request_id:
        manifest += f"request-id:{request_id};"
    manifest += f"ts:{ts};"
    expected = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)


def _dt(value):
    parsed = parse_datetime(value) if isinstance(value, str) else None
    return parsed if parsed is None or parsed.tzinfo else timezone.make_aware(parsed)


def sync_from_preapproval(pid):
    """Traz o estado real do Mercado Pago e o aplica à assinatura que NÓS vinculamos a esse ID."""
    with transaction.atomic():
        sub = Subscription.objects.select_for_update().select_related("plan", "company").filter(external_subscription_id=str(pid)).first()
        if sub is None:
            return None
        data = get_preapproval(pid)
        status = data.get("status")
        now = timezone.now()
        if status == "authorized":
            plan = sub.pending_plan or sub.plan
            cycle = sub.pending_cycle if sub.pending_plan_id else sub.billing_cycle
            try:
                amount = Decimal(str((data.get("auto_recurring") or {}).get("transaction_amount")))
            except (InvalidOperation, TypeError):
                amount = None
            if amount is None or amount != plan_amount(plan, cycle):
                BillingAuditLog.objects.create(subscription=sub, company=sub.company, action="mercadopago:amount_mismatch",
                                               metadata={"plan": plan.code, "amount": str(amount)})
                return sub
            nxt = _dt(data.get("next_payment_date")) or (now + timedelta(days=366 if cycle == "yearly" else 31))
            end = nxt + timedelta(days=settings.BILLING_GRACE_DAYS)
            if sub.plan_id != plan.pk:
                sub.plan = plan
            sub.billing_cycle = cycle
            sub.pending_plan = None
            sub.external_customer_id = str(data.get("payer_id") or sub.external_customer_id)[:100]
            if sub.status == SubscriptionStatus.ACTIVE:
                sub.current_period_end = end
                sub.save(update_fields=["plan", "pending_plan", "billing_cycle", "external_customer_id", "current_period_end", "updated_at"])
            elif sub.status == SubscriptionStatus.CANCELED:
                # Reassinatura: o fluxo administrativo proíbe cancelada→ativa; aqui só vale com estado verificado no MP.
                old = sub.status
                sub.status, sub.current_period_start, sub.current_period_end = SubscriptionStatus.ACTIVE, now, end
                sub.save(update_fields=["plan", "pending_plan", "billing_cycle", "external_customer_id", "status", "current_period_start", "current_period_end", "updated_at"])
                BillingAuditLog.objects.create(subscription=sub, company=sub.company, action="mercadopago:reactivated", from_status=old, to_status=sub.status)
            else:
                sub.save(update_fields=["plan", "pending_plan", "billing_cycle", "external_customer_id", "updated_at"])
                transition_subscription(sub, SubscriptionStatus.ACTIVE, source="mercadopago:authorized", period_start=now, period_end=end)
        elif status == "paused" and sub.status in (SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING):
            transition_subscription(sub, SubscriptionStatus.PAST_DUE, source="mercadopago:paused")
        elif status == "cancelled" and sub.status != SubscriptionStatus.CANCELED:
            transition_subscription(sub, SubscriptionStatus.CANCELED, source="mercadopago:cancelled")
        return sub


def process_notification(*, topic, data_id, event_key):
    """Idempotente por event_key. Retorna dict com o resultado; levanta MercadoPagoError se a consulta falhar (o MP reenvia)."""
    topic = str(topic or "")
    if topic == "payment":
        with transaction.atomic():
            try:
                with transaction.atomic():
                    BillingEvent.objects.create(provider=PROVIDER, event_id=event_key[:200], event_type="payment", payload={"data_id": str(data_id)[:80]}, processed_at=timezone.now())
            except IntegrityError:
                return {"received": True, "duplicate": True}
            result = process_payment(data_id)
        return {"received": True, "duplicate": False, **result}
    if topic not in ("subscription_preapproval", "subscription_authorized_payment", "preapproval", "authorized_payment"):
        return {"received": True, "ignored": True}
    with transaction.atomic():
        try:
            with transaction.atomic():
                record = BillingEvent.objects.create(provider=PROVIDER, event_id=event_key[:200], event_type=topic[:100], payload={"data_id": str(data_id)[:80]})
        except IntegrityError:
            return {"received": True, "duplicate": True}
        pid, past_due = data_id, False
        if topic.endswith("authorized_payment"):
            payment = get_authorized_payment(data_id)
            pid = payment.get("preapproval_id")
            past_due = (payment.get("status") or "") in ("rejected", "recycling", "cancelled")
        sub = sync_from_preapproval(pid) if pid else None
        if sub and past_due and sub.status == SubscriptionStatus.ACTIVE:
            transition_subscription(sub, SubscriptionStatus.PAST_DUE, source="mercadopago:payment_failed", metadata={"payment_id": str(data_id)})
        record.subscription = sub
        record.processed_at = timezone.now()
        record.save(update_fields=["subscription", "processed_at"])
    return {"received": True, "duplicate": False, "matched": sub is not None}
