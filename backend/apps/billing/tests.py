import hashlib
import hmac
import json

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.accounts.models import Company, User
from .models import BillingAuditLog, BillingEvent, Plan, Subscription, SubscriptionStatus
from .services import process_provider_event, transition_subscription, verify_webhook_signature


@pytest.fixture
def tenant():
    company = Company.objects.create(name="Billing Co", slug="billing-co")
    plan = Plan.objects.create(code="billing-test", name="Test", max_users=3, ai_monthly_token_limit=1000)
    subscription = Subscription.objects.create(company=company, plan=plan, status=SubscriptionStatus.TRIALING,
        current_period_start=timezone.now(), external_customer_id="cus_123", external_subscription_id="sub_123")
    return company, plan, subscription


@pytest.mark.django_db
def test_transition_is_audited_and_terminal_cancel_cannot_reactivate(tenant):
    _, _, sub = tenant
    transition_subscription(sub, SubscriptionStatus.ACTIVE)
    assert BillingAuditLog.objects.count() == 1
    transition_subscription(sub, SubscriptionStatus.CANCELED)
    with pytest.raises(ValidationError):
        transition_subscription(sub, SubscriptionStatus.ACTIVE)


def test_hmac_signature_checks_timestamp_and_bytes():
    body = b'{"id":"evt_1"}'
    timestamp = "1700000000"
    digest = hmac.new(b"secret", timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(body, f"t={timestamp},v1={digest}", secret="secret", now=1700000000)
    assert not verify_webhook_signature(body + b"x", f"t={timestamp},v1={digest}", secret="secret", now=1700000000)
    assert not verify_webhook_signature(body, f"t={timestamp},v1={digest}", secret="secret", now=1700001000)


@pytest.mark.django_db
def test_event_is_idempotent_and_tenant_lookup_uses_persisted_ids(tenant):
    _, _, sub = tenant
    event = {"id": "evt_1", "type": "invoice.payment_failed", "data": {"object": {"customer": "cus_123", "company_id": 999}}}
    assert process_provider_event(event)["matched"] is True
    assert process_provider_event(event)["duplicate"] is True
    sub.refresh_from_db()
    assert sub.status == SubscriptionStatus.PAST_DUE
    assert BillingEvent.objects.count() == 1


@pytest.mark.django_db
def test_public_webhook_disabled_without_secret(settings):
    settings.BILLING_WEBHOOK_SECRET = ""
    client = APIClient()
    response = client.post("/api/billing/webhook/", {"id": "evt"}, format="json", secure=True)
    assert response.status_code == 503


@pytest.mark.django_db
def test_platform_endpoint_requires_platform_admin(tenant):
    company, _, _ = tenant
    member = User.objects.create_user(email="member@example.test", password="pass", company=company)
    client = APIClient()
    client.force_authenticate(member)
    assert client.get("/api/billing/platform/", secure=True).status_code == 403


@pytest.mark.django_db
def test_platform_endpoint_lists_for_platform_admin(tenant):
    _, _, _ = tenant
    admin = User.objects.create_superuser(email="platform@example.test", password="pass")
    client = APIClient()
    client.force_authenticate(admin)
    response = client.get("/api/billing/platform/", secure=True)
    assert response.status_code == 200
    assert len(response.data) == 1
