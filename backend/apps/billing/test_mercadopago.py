import hashlib
import hmac
import time
from datetime import timedelta
from decimal import Decimal
from unittest import mock

import httpx
import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.testing import client_for, make_company, make_user
from .models import BillingAuditLog, BillingEvent, Plan, Subscription, SubscriptionStatus
from . import mercadopago as mp

SECRET = "whsec"


@pytest.fixture(autouse=True)
def cfg(settings):
    settings.MERCADOPAGO_ACCESS_TOKEN = "APP_USR-token-secreto"
    settings.MERCADOPAGO_WEBHOOK_SECRET = SECRET
    settings.BILLING_GRACE_DAYS = 3


@pytest.fixture
def pro(db):
    company = make_company("Cliente", plan="starter")
    plan = Plan.objects.get(code="professional")
    plan.price_monthly = Decimal("199.90")
    plan.save()
    return company, plan, make_user(company, "adm@cliente.com")


def resp(_code=200, **js):
    return httpx.Response(_code, json=js, request=httpx.Request("GET", "x"))


def signed(data_id, request_id="req-1", ts=None):
    ts = str(ts or int(time.time()))
    manifest = f"id:{data_id.lower()};request-id:{request_id};ts:{ts};"
    return {"x-signature": f"ts={ts},v1=" + hmac.new(SECRET.encode(), manifest.encode(), hashlib.sha256).hexdigest(), "x-request-id": request_id}


def hook(data_id, topic="subscription_preapproval", **kw):
    return APIClient().post(f"/api/billing/mercadopago/webhook/?type={topic}&data.id={data_id}", {"type": topic, "data": {"id": data_id}}, format="json", headers=signed(data_id, **kw))


def test_checkout_creates_preapproval_and_stores_pending_plan(pro):
    company, plan, admin = pro
    with mock.patch("apps.billing.mercadopago.httpx.request", return_value=resp(id="PRE123", init_point="https://mp/checkout/PRE123")) as req:
        r = client_for(admin).post("/api/billing/checkout/", {"plan_code": "professional"}, format="json")
    assert r.status_code == 200 and r.data["checkout_url"] == "https://mp/checkout/PRE123"
    body = req.call_args.kwargs["json"]
    assert body["auto_recurring"]["transaction_amount"] == 199.9 and body["external_reference"] == str(company.subscription.pk)
    assert req.call_args.kwargs["headers"]["Authorization"] == "Bearer APP_USR-token-secreto"
    sub = Subscription.objects.get(company=company)
    assert sub.external_subscription_id == "PRE123" and sub.pending_plan_id == plan.pk and sub.plan.code == "starter"


def test_checkout_requires_admin_price_and_config(pro, settings):
    company, plan, admin = pro
    staff = make_user(company, "st@cliente.com", role="staff")
    assert client_for(staff).post("/api/billing/checkout/", {"plan_code": "professional"}, format="json").status_code == 403
    Plan.objects.filter(pk=plan.pk).update(price_monthly=0)
    assert client_for(admin).post("/api/billing/checkout/", {"plan_code": "professional"}, format="json").status_code == 400
    settings.MERCADOPAGO_ACCESS_TOKEN = ""
    assert client_for(admin).post("/api/billing/checkout/", {"plan_code": "professional"}, format="json").status_code == 503


def test_mp_error_never_leaks_token(pro):
    _, _, admin = pro
    with mock.patch("apps.billing.mercadopago.httpx.request", return_value=resp(400, message="invalid payer")):
        r = client_for(admin).post("/api/billing/checkout/", {"plan_code": "professional"}, format="json")
    assert r.status_code == 502 and "APP_USR" not in str(r.data)


def start(company, plan):
    sub = company.subscription
    sub.external_subscription_id, sub.pending_plan = "PRE123", plan
    sub.save()
    return sub


def test_signature_rules():
    assert mp.verify_signature(signature=signed("PRE1")["x-signature"], request_id="req-1", data_id="PRE1")
    assert not mp.verify_signature(signature=signed("PRE1")["x-signature"], request_id="req-1", data_id="OUTRO")
    assert not mp.verify_signature(signature=signed("PRE1")["x-signature"], request_id="req-2", data_id="PRE1")
    old = signed("PRE1", ts=int(time.time()) - 3600)
    assert not mp.verify_signature(signature=old["x-signature"], request_id="req-1", data_id="PRE1")
    assert not mp.verify_signature(signature="", request_id="r", data_id="x")


def test_webhook_rejects_bad_signature_and_disabled(pro, settings):
    r = APIClient().post("/api/billing/mercadopago/webhook/?type=subscription_preapproval&data.id=PRE123", {}, format="json", headers={"x-signature": "ts=1,v1=00", "x-request-id": "r"})
    assert r.status_code == 400
    settings.MERCADOPAGO_WEBHOOK_SECRET = ""
    assert hook("PRE123").status_code == 503


def test_authorized_activates_plan_and_period_idempotently(pro):
    company, plan, _ = pro
    start(company, plan)
    nxt = (timezone.now() + timedelta(days=30)).isoformat()
    mp_state = resp(id="PRE123", status="authorized", payer_id=777, next_payment_date=nxt, auto_recurring={"transaction_amount": 199.9})
    with mock.patch("apps.billing.mercadopago.httpx.request", return_value=mp_state) as req:
        r1, r2 = hook("PRE123"), hook("PRE123")
    assert r1.status_code == 200 and r1.data["matched"] and r2.data["duplicate"]
    assert req.call_count == 1
    sub = Subscription.objects.get(company=company)
    assert sub.status == "active" and sub.plan.code == "professional" and sub.pending_plan is None and sub.external_customer_id == "777"
    assert sub.current_period_end > timezone.now() + timedelta(days=32) and sub.is_valid
    assert BillingEvent.objects.filter(provider="mercadopago").count() == 1


def test_amount_mismatch_does_not_activate_or_change_plan(pro):
    company, plan, _ = pro
    start(company, plan)
    with mock.patch("apps.billing.mercadopago.httpx.request", return_value=resp(status="authorized", auto_recurring={"transaction_amount": 1.0})):
        hook("PRE123")
    sub = Subscription.objects.get(company=company)
    assert sub.plan.code == "starter" and sub.pending_plan_id == plan.pk   # plano não mudou, checkout segue pendente
    assert BillingAuditLog.objects.filter(action="mercadopago:amount_mismatch").exists()


def test_unknown_preapproval_is_ignored_and_tenant_not_taken_from_payload(pro):
    company, plan, _ = pro
    other = make_company("Outra", plan="starter")
    start(company, plan)
    with mock.patch("apps.billing.mercadopago.httpx.request", return_value=resp(status="cancelled", external_reference=str(other.subscription.pk))) as req:
        r = hook("DESCONHECIDO")
    assert r.data["matched"] is False and req.call_count == 0
    before = other.subscription.status
    other.subscription.refresh_from_db(); assert other.subscription.status == before == "active"


def test_paused_and_cancelled_and_resubscribe(pro):
    company, plan, _ = pro
    sub = start(company, plan)
    sub.status = "active"; sub.save()
    with mock.patch("apps.billing.mercadopago.httpx.request", return_value=resp(status="paused")):
        hook("PRE123", request_id="a")
    sub.refresh_from_db(); assert sub.status == "past_due"
    with mock.patch("apps.billing.mercadopago.httpx.request", return_value=resp(status="cancelled")):
        hook("PRE123", request_id="b")
    sub.refresh_from_db(); assert sub.status == "canceled" and not sub.is_valid
    # nova assinatura aprovada depois de cancelar
    sub.pending_plan = plan; sub.external_subscription_id = "PRE999"; sub.save()
    with mock.patch("apps.billing.mercadopago.httpx.request", return_value=resp(status="authorized", auto_recurring={"transaction_amount": 199.9})):
        hook("PRE999", request_id="c")
    sub.refresh_from_db(); assert sub.status == "active" and sub.is_valid
    assert BillingAuditLog.objects.filter(action="mercadopago:reactivated").exists()


def test_rejected_payment_marks_past_due(pro):
    company, plan, _ = pro
    sub = start(company, plan); sub.status = "active"; sub.save()
    answers = [resp(preapproval_id="PRE123", status="rejected"), resp(status="authorized", auto_recurring={"transaction_amount": 199.9})]
    with mock.patch("apps.billing.mercadopago.httpx.request", side_effect=answers):
        hook("PAY1", topic="subscription_authorized_payment", request_id="p1")
    sub.refresh_from_db(); assert sub.status == "past_due"


def test_cancel_endpoint(pro):
    company, plan, admin = pro
    sub = start(company, plan); sub.status = "active"; sub.save()
    answers = [resp(status="cancelled"), resp(status="cancelled")]
    with mock.patch("apps.billing.mercadopago.httpx.request", side_effect=answers) as req:
        r = client_for(admin).post("/api/billing/cancel/", {}, format="json")
    assert r.status_code == 200 and r.data["status"] == "canceled"
    assert req.call_args_list[0].args[0] == "PUT"


def test_mp_failure_returns_502_so_mp_retries(pro):
    company, plan, _ = pro
    start(company, plan)
    with mock.patch("apps.billing.mercadopago.httpx.request", return_value=resp(500, message="x")):
        assert hook("PRE123").status_code == 502
    assert BillingEvent.objects.count() == 0      # nada gravado: a reentrega será processada


def test_summary_reports_checkout_enabled(pro):
    _, _, admin = pro
    r = client_for(admin).get("/api/billing/summary/")
    assert r.data["payment_provider"]["checkout_enabled"] is True and r.data["payment_provider"]["provider"] == "mercadopago"
