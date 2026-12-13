from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Company, User
from apps.ai.models import AgentRun, Conversation, Execution, Mode
from apps.billing import tokens
from apps.billing.models import (
    ModelWeight, Plan, Subscription, SubscriptionStatus, TokenPackage, TokenPurchase, TokenTransaction,
)
from apps.billing.services import ensure_default_plans


@pytest.fixture
def setup(db):
    ensure_default_plans()
    company = Company.objects.create(name="Tok Co", slug="tok-co")
    plan = Plan.objects.get(code="starter")
    sub = Subscription.objects.create(company=company, plan=plan, status=SubscriptionStatus.ACTIVE,
                                      current_period_start=timezone.now(), current_period_end=timezone.now() + timedelta(days=30))
    admin = User.objects.create_user(email="adm@tok.com", password="Xx12345678!z", company=company, role="admin")
    return company, plan, sub, admin


def make_run(company, admin, tokens_in=1000, tokens_out=500, model="gemini-3.5-flash-lite", provider="gemini", own_key=False):
    conv = Conversation.objects.create(company=company, user=admin, title="t")
    ex = Execution.objects.create(company=company, conversation=conv, user=admin, mode=Mode.QUICK, question="q")
    return AgentRun.objects.create(company=company, execution=ex, agent="master", phase="quick", status="completed",
                                   provider=provider, model=model, input_tokens=tokens_in, output_tokens=tokens_out, own_key=own_key)


def test_default_plans_have_prices_and_packages(setup):
    assert Plan.objects.get(code="professional").price_monthly == 449
    assert Plan.objects.get(code="professional").price_yearly == 4308
    assert TokenPackage.objects.count() == 3


def test_weights(db):
    assert tokens.weight_for("gemini", "gemini-3.5-flash-lite") == 2
    assert tokens.weight_for("anthropic", "claude-sonnet-5-5-20261001") == 9
    assert tokens.weight_for("anthropic", "claude-opus-9") == 18  # família
    assert tokens.weight_for("x", "desconhecido") == 4
    assert tokens.cost_in_tokens(1500, Decimal("0.5")) == 750
    assert tokens.cost_in_tokens(1, Decimal("0.25")) == 1  # sempre arredonda para cima


def test_db_weight_overrides_default(db):
    ModelWeight.objects.create(provider="gemini", model="gemini-3.5-flash-lite", weight=Decimal("3"))
    assert tokens.weight_for("gemini", "gemini-3.5-flash-lite") == 3


def test_first_use_grants_plan_allotment_and_ledger(setup):
    company, plan, _, _ = setup
    assert tokens.balance(company) == plan.ai_monthly_token_limit == 1_000_000
    tx = TokenTransaction.objects.get()
    assert tx.kind == "grant" and tx.amount == 1_000_000


def test_run_debits_weighted_and_is_idempotent(setup):
    company, _, _, admin = setup
    run = make_run(company, admin)  # 1500 reais × 2 = 3000
    assert tokens.balance(company) == 1_000_000 - 3000
    assert tokens.debit_for_run(run) is None  # segunda vez não debita
    assert tokens.balance(company) == 1_000_000 - 3000
    debit = TokenTransaction.objects.get(kind="debit")
    assert debit.amount == -3000 and debit.run_id == run.pk and debit.weight == 2 and debit.real_tokens == 1500


def test_own_key_does_not_debit(setup):
    company, _, _, admin = setup
    make_run(company, admin, own_key=True)
    assert tokens.balance(company) == 1_000_000
    assert not TokenTransaction.objects.filter(kind="debit").exists()


def test_ledger_is_immutable(setup):
    company, _, _, _ = setup
    tokens.balance(company)
    tx = TokenTransaction.objects.first()
    tx.description = "x"
    with pytest.raises(TypeError):
        tx.save()
    with pytest.raises(TypeError):
        tx.delete()
    with pytest.raises(TypeError):
        TokenTransaction.objects.all().update(amount=0)
    with pytest.raises(TypeError):
        TokenTransaction.objects.all().delete()


def test_consumption_order_plan_then_pack_then_bonus(setup):
    company, plan, _, admin = setup
    wallet = tokens.sync(company)
    pack = TokenPackage.objects.get(code="pequeno")
    tokens.grant_pack(company, pack)
    # esgota quase todo o plano: 999_000 do plano restantes → consome plano primeiro
    run = make_run(company, admin, tokens_in=499_500, tokens_out=0, model="gpt-5.4-nano", provider="openai")  # ×1
    s = tokens.summary(company)
    assert s["plan_balance"] == 1_000_000 - 499_500 and s["pack_balance"] == 1_000_000
    make_run(company, admin, tokens_in=600_000, tokens_out=0, model="gpt-5.4-nano", provider="openai")
    s = tokens.summary(company)
    assert s["plan_balance"] == 0 and s["pack_balance"] == 1_000_000 - 99_500
    assert run.pk


def test_shortfall_floors_at_zero_and_blocks_next(setup):
    company, _, _, admin = setup
    tokens.sync(company)
    make_run(company, admin, tokens_in=2_000_000, tokens_out=0, model="gpt-5.4-nano", provider="openai")
    assert tokens.balance(company) == 0
    debit = TokenTransaction.objects.get(kind="debit")
    assert debit.metadata["uncovered"] == 1_000_000
    from apps.ai.services import LimitExceeded, check_monthly_limits
    with pytest.raises(LimitExceeded):
        check_monthly_limits(company)


def test_cycle_renewal_expires_and_regrants(setup):
    company, plan, _, admin = setup
    make_run(company, admin)
    wallet = tokens.sync(company)
    wallet.cycle_end = timezone.now() - timedelta(seconds=1)
    wallet.save()
    from apps.billing.models import TokenLot
    TokenLot.objects.filter(wallet=wallet, kind="plan").update(expires_at=timezone.now() - timedelta(seconds=1))
    assert tokens.balance(company) == 1_000_000
    kinds = list(TokenTransaction.objects.order_by("id").values_list("kind", flat=True))
    assert kinds == ["grant", "debit", "expire", "grant"]


def test_trial_gets_welcome_tokens_then_upgrade_regrants(setup):
    company, plan, sub, _ = setup
    sub.status = SubscriptionStatus.TRIALING
    sub.save()
    assert tokens.balance(company) == plan.trial_tokens == 100_000
    sub.status = SubscriptionStatus.ACTIVE
    sub.save()
    assert tokens.balance(company) == 1_000_000


def test_no_subscription_no_tokens(db):
    company = Company.objects.create(name="Sem", slug="sem")
    assert tokens.balance(company) == 0


def test_alerts_flip_at_80_and_100(setup, mailoutbox, django_capture_on_commit_callbacks):
    company, _, _, admin = setup
    tokens.sync(company)
    with django_capture_on_commit_callbacks(execute=True):
        make_run(company, admin, tokens_in=810_000, tokens_out=0, model="gpt-5.4-nano", provider="openai")
    wallet = tokens.get_wallet(company)
    assert wallet.alert80_sent and not wallet.alert100_sent
    assert tokens.summary(company)["level"] == "warning"
    with django_capture_on_commit_callbacks(execute=True):
        make_run(company, admin, tokens_in=300_000, tokens_out=0, model="gpt-5.4-nano", provider="openai")
    wallet.refresh_from_db()
    assert wallet.alert100_sent
    assert tokens.summary(company)["level"] == "exhausted"
    assert len(mailoutbox) == 2


def test_platform_model_gated_by_plan_weight(setup, settings):
    from apps.ai import services
    company, plan, _, _ = setup
    settings.WTX_AI_ENABLED = True
    settings.WTX_AI_PROVIDER_ORDER = ["gemini"]
    settings.WTX_AI_KEYS = {"gemini": "k"}
    settings.WTX_AI_MODELS = {"gemini": "gemini-3.8-flash"}  # peso 7 > 2 do Starter
    assert services.candidates_for(company) == [] or all(c.provider.code != "gemini" for c in services.candidates_for(company))
    settings.WTX_AI_MODELS = {"gemini": "gemini-3.5-flash-lite"}
    assert any(c.provider.code == "gemini" for c in services.candidates_for(company))


def test_adjust_grant_and_debit(setup):
    company, _, _, admin = setup
    tokens.adjust(company, 5000, "cortesia", actor=admin)
    assert tokens.balance(company) == 1_005_000
    tokens.adjust(company, -1000, "correção", actor=admin)
    assert tokens.balance(company) == 1_004_000
    assert TokenTransaction.objects.filter(kind="adjust", amount=-1000).exists()


def test_big_pack_bonus_when_low(setup):
    company, _, _, admin = setup
    tokens.sync(company)
    make_run(company, admin, tokens_in=900_000, tokens_out=0, model="gpt-5.4-nano", provider="openai")
    tokens.grant_pack(company, TokenPackage.objects.get(code="grande"))
    s = tokens.summary(company)
    assert s["pack_balance"] == 20_000_000 + 2_000_000


def test_confirm_purchase_idempotent_and_amount_checked(setup):
    company, _, _, admin = setup
    pack = TokenPackage.objects.get(code="medio")
    purchase = tokens.create_purchase(company, pack, admin)
    with pytest.raises(ValueError):
        tokens.confirm_purchase(purchase.pk, paid_amount=1)
    assert tokens.confirm_purchase(purchase.pk, paid_amount="59.00", external_id="pay1") is True
    assert tokens.confirm_purchase(purchase.pk) is False
    assert tokens.summary(company)["pack_balance"] == 5_000_000


def api(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def test_wallet_and_transactions_endpoints(setup):
    company, _, _, admin = setup
    make_run(company, admin)
    c = api(admin)
    r = c.get("/api/billing/tokens/wallet/")
    assert r.status_code == 200 and r.json()["balance"] == 1_000_000 - 3000 and r.json()["estimated_replies"] > 0
    r = c.get("/api/billing/tokens/transactions/?kind=debit")
    assert r.json()["count"] == 1 and r.json()["results"][0]["amount"] == -3000
    r = c.get("/api/billing/tokens/catalog/")
    assert len(r.json()["packages"]) == 3 and r.json()["weights"]


def test_wallet_is_tenant_isolated(setup):
    company, _, _, admin = setup
    other = Company.objects.create(name="Outra", slug="outra")
    Subscription.objects.create(company=other, plan=Plan.objects.get(code="professional"), status=SubscriptionStatus.ACTIVE)
    u = User.objects.create_user(email="o@o.com", password="Xx12345678!z", company=other, role="admin")
    make_run(company, admin)
    assert api(u).get("/api/billing/tokens/wallet/").json()["balance"] == 6_000_000


def test_purchase_requires_active_subscription_and_admin(setup, monkeypatch):
    company, _, sub, admin = setup
    pack = TokenPackage.objects.get(code="pequeno")
    monkeypatch.setattr("apps.billing.mercadopago.enabled", lambda: True)
    monkeypatch.setattr("apps.billing.mercadopago.create_preference", lambda p: "https://mp.example/checkout")
    r = api(admin).post("/api/billing/tokens/purchase/", {"package_id": pack.pk}, format="json")
    assert r.status_code == 201 and r.json()["checkout_url"].startswith("https://")
    staff = User.objects.create_user(email="s@tok.com", password="Xx12345678!z", company=company, role="staff")
    assert api(staff).post("/api/billing/tokens/purchase/", {"package_id": pack.pk}, format="json").status_code == 403
    sub.status = SubscriptionStatus.TRIALING
    sub.save()
    assert api(admin).post("/api/billing/tokens/purchase/", {"package_id": pack.pk}, format="json").status_code == 403


def test_payment_webhook_credits_once_and_checks_amount(setup, monkeypatch):
    from apps.billing import mercadopago
    company, _, _, admin = setup
    purchase = tokens.create_purchase(company, TokenPackage.objects.get(code="pequeno"), admin)
    pay = {"status": "approved", "external_reference": f"tokens:{purchase.pk}", "transaction_amount": 14.90}
    monkeypatch.setattr(mercadopago, "get_payment", lambda pid: pay)
    r = mercadopago.process_notification(topic="payment", data_id="111", event_key="k1")
    assert r["credited"] is True
    assert mercadopago.process_notification(topic="payment", data_id="111", event_key="k1")["duplicate"] is True
    assert mercadopago.process_notification(topic="payment", data_id="111", event_key="k2")["credited"] is False
    assert tokens.summary(company)["pack_balance"] == 1_000_000
    purchase2 = tokens.create_purchase(company, TokenPackage.objects.get(code="medio"), admin)
    pay2 = {"status": "approved", "external_reference": f"tokens:{purchase2.pk}", "transaction_amount": 1.0}
    monkeypatch.setattr(mercadopago, "get_payment", lambda pid: pay2)
    assert mercadopago.process_notification(topic="payment", data_id="222", event_key="k3")["amount_mismatch"] is True
    assert TokenPurchase.objects.get(pk=purchase2.pk).status == "pending"


def test_platform_adjust_endpoint_requires_platform_admin(setup):
    company, _, _, admin = setup
    assert api(admin).post("/api/billing/platform/tokens/adjust/", {"company_id": company.pk, "amount": 10, "reason": "x"}, format="json").status_code == 403
    root = User.objects.create_user(email="root@w.com", password="Xx12345678!z", is_platform_admin=True)
    r = api(root).post("/api/billing/platform/tokens/adjust/", {"company_id": company.pk, "amount": 10, "reason": "teste"}, format="json")
    assert r.status_code == 200 and r.json()["balance"] == 1_000_010


def test_yearly_checkout_uses_yearly_price_and_validates_amount(setup, monkeypatch):
    from apps.billing import mercadopago
    company, plan, sub, admin = setup
    sent = {}
    monkeypatch.setattr(mercadopago, "enabled", lambda: True)
    monkeypatch.setattr(mercadopago, "_call", lambda m, path, json=None: sent.update(body=json) or {"id": "PRE9", "init_point": "https://mp/x"})
    pro = Plan.objects.get(code="professional")
    url = mercadopago.start_checkout(sub, pro, "a@b.com", "yearly")
    assert url == "https://mp/x"
    rec = sent["body"]["auto_recurring"]
    assert rec["frequency"] == 12 and rec["transaction_amount"] == 4308.0
    sub.refresh_from_db()
    assert sub.pending_cycle == "yearly"
    monkeypatch.setattr(mercadopago, "get_preapproval", lambda pid: {"status": "authorized", "auto_recurring": {"transaction_amount": 449.0}})
    mercadopago.sync_from_preapproval("PRE9")
    sub.refresh_from_db()
    assert sub.pending_plan_id == pro.pk  # valor mensal não confere com o anual: não aplica
    monkeypatch.setattr(mercadopago, "get_preapproval", lambda pid: {"status": "authorized", "auto_recurring": {"transaction_amount": 4308.0}})
    mercadopago.sync_from_preapproval("PRE9")
    sub.refresh_from_db()
    assert sub.plan_id == pro.pk and sub.billing_cycle == "yearly" and sub.pending_plan_id is None
    assert sub.current_period_end > timezone.now() + timedelta(days=300)
    with pytest.raises(mercadopago.MercadoPagoError):
        mercadopago.start_checkout(sub, pro, "a@b.com", "weekly")


def test_contact_limit_blocks_new_but_not_existing(setup):
    from apps.crm.models import Contact
    company, plan, _, admin = setup
    plan.max_contacts = 2
    plan.save()
    c = api(admin)
    for i in range(2):
        assert c.post("/api/crm/contacts/", {"name": f"C{i}"}, format="json").status_code == 201
    r = c.post("/api/crm/contacts/", {"name": "C3"}, format="json")
    assert r.status_code == 403 and "contatos" in r.json()["detail"]
    assert Contact.objects.filter(company=company).count() == 2


def test_knowledge_limit(setup):
    company, plan, _, admin = setup
    plan.features = {**plan.features, "knowledge": True}
    plan.max_rag_mb = 1
    plan.save()
    c = api(admin)
    for i in range(5):
        ok = c.post("/api/phase4/knowledge/documents/", {"title": f"d{i}", "content": "x" * 200_000}, format="json")
        assert ok.status_code == 201, ok.content
    big = c.post("/api/phase4/knowledge/documents/", {"title": "b", "content": "y" * 200_000}, format="json")
    assert big.status_code == 403 and "MB" in big.json()["detail"]


def test_plan_rate_limit_per_company(setup):
    from django.core.cache import cache
    from apps.billing.limits import PlanRateThrottle
    company, plan, _, admin = setup
    cache.clear()
    plan.rate_limit_per_minute = 3
    plan.save()

    class R:
        user = admin
    t = PlanRateThrottle()
    assert [t.allow_request(R, None) for _ in range(5)] == [True, True, True, False, False]
    assert 0 < t.wait() <= 60


def test_coupon_redeem_flow(setup):
    from apps.billing.models import Coupon
    company, _, sub, admin = setup
    Coupon.objects.create(code="  boas-vindas ", tokens=50_000, max_redemptions=1)
    c = api(admin)
    r = c.post("/api/billing/coupons/redeem/", {"code": "Boas-Vindas"}, format="json")
    assert r.status_code == 200 and r.json()["tokens"] == 50_000 and r.json()["balance"] == 1_050_000
    assert c.post("/api/billing/coupons/redeem/", {"code": "BOAS-VINDAS"}, format="json").json()["detail"] == "Sua empresa já usou este cupom."
    assert c.post("/api/billing/coupons/redeem/", {"code": "NAOEXISTE"}, format="json").json()["detail"] == "Cupom inválido ou expirado."
    other = Company.objects.create(name="Outra", slug="outra2")
    Subscription.objects.create(company=other, plan=Plan.objects.get(code="starter"), status=SubscriptionStatus.ACTIVE)
    u2 = User.objects.create_user(email="o2@o.com", password="Xx12345678!z", company=other, role="admin")
    assert api(u2).post("/api/billing/coupons/redeem/", {"code": "BOAS-VINDAS"}, format="json").json()["detail"] == "Cupom inválido ou expirado."  # esgotado


def test_coupon_expired_inactive_and_staff_denied(setup):
    from apps.billing.models import Coupon
    company, _, _, admin = setup
    Coupon.objects.create(code="VELHO", tokens=1, valid_until=timezone.now() - timedelta(days=1), max_redemptions=5)
    Coupon.objects.create(code="OFF", tokens=1, is_active=False, max_redemptions=5)
    c = api(admin)
    for code in ("VELHO", "OFF"):
        assert c.post("/api/billing/coupons/redeem/", {"code": code}, format="json").status_code == 400
    staff = User.objects.create_user(email="st@tok.com", password="Xx12345678!z", company=company, role="staff")
    assert api(staff).post("/api/billing/coupons/redeem/", {"code": "VELHO"}, format="json").status_code == 403
