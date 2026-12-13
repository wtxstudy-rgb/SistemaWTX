import io
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Company, User
from apps.billing import intelligence, tokens
from apps.billing.models import BillingAuditLog, Plan, PlatformGoal, Subscription, SubscriptionStatus
from apps.billing.services import ensure_default_plans


def mk(name, plan, status="active", cycle="monthly", days=30):
    c = Company.objects.create(name=name, slug=name.lower().replace(" ", "-").replace("=", ""))
    s = Subscription.objects.create(company=c, plan=Plan.objects.get(code=plan), status=status, billing_cycle=cycle,
                                    current_period_start=timezone.now(), current_period_end=timezone.now() + timedelta(days=days))
    return c, s


@pytest.fixture
def root(db):
    ensure_default_plans()
    return User.objects.create_user(email="root@wtx.com", password="Xx12345678!z", is_platform_admin=True)


def client(u):
    c = APIClient()
    c.force_authenticate(u)
    return c


def test_mrr_arr_arpu_counts(root):
    mk("A", "professional")                  # 449
    mk("B", "starter", cycle="yearly")       # 1428/12 = 119
    mk("T", "starter", status="trialing", days=2)
    mk("P", "starter", status="past_due")
    m = intelligence.metrics()
    assert m["revenue"]["mrr"] == Decimal("568.00") and m["revenue"]["arr"] == Decimal("6816.00")
    assert m["revenue"]["arpu"] == Decimal("284.00")
    assert m["customers"]["paying"] == 2 and m["customers"]["trialing"] == 1 and m["customers"]["past_due"] == 1
    assert m["acquisition"]["cac"] is None


def test_churn_and_ltv(root):
    mk("A", "professional")
    mk("B", "professional")
    _, gone = mk("C", "professional", status="canceled")
    BillingAuditLog.objects.create(subscription=gone, company=gone.company, action="x", from_status="active", to_status="canceled")
    m = intelligence.metrics()
    assert m["retention"]["churn_30d_percent"] == pytest.approx(33.3, abs=0.1)  # 1 cancelado de 3 no início
    assert m["revenue"]["ltv"] == (Decimal("449.00") / Decimal("0.333")).quantize(Decimal("0.01"))


def test_no_churn_means_no_ltv(root):
    mk("A", "professional")
    m = intelligence.metrics()
    assert m["retention"]["churn_30d_percent"] == 0.0 and m["revenue"]["ltv"] is None


def test_health_and_alerts(root):
    c, s = mk("Quieta", "professional")
    h = intelligence.company_health(s)
    assert h["score"] < 70 and any("sem uso de IA" in r for r in h["reasons"])
    mk("Devedora", "starter", status="past_due")
    mk("Fim", "starter", status="trialing", days=2)
    kinds = {a["kind"] for a in intelligence.alerts()}
    assert {"past_due", "trial_ending"} <= kinds


def test_tokens_exhausted_alert(root):
    c, s = mk("Esgotada", "starter")
    w = tokens.sync(c)
    w.alert100_sent = True
    w.save()
    assert any(a["kind"] == "tokens_exhausted" for a in intelligence.alerts())


def test_endpoints_are_platform_admin_only(root):
    c, _ = mk("A", "professional")
    adm = User.objects.create_user(email="a@a.com", password="Xx12345678!z", company=c, role="admin")
    for path in ("", "export/", "goals/"):
        assert client(adm).get(f"/api/billing/platform/intelligence/{path}").status_code in (403, 405)
    assert client(adm).post("/api/billing/platform/intelligence/chat/", {"question": "oi tudo"}, format="json").status_code == 403
    r = client(root).get("/api/billing/platform/intelligence/")
    assert r.status_code == 200 and {"metrics", "alerts", "goals", "companies"} <= set(r.json())


def test_goals_progress(root):
    mk("A", "professional")
    r = client(root).put("/api/billing/platform/intelligence/goals/", {"metric": "mrr", "target": "1000"}, format="json")
    assert r.status_code == 200 and r.json()[0]["percent"] == 45
    assert client(root).put("/api/billing/platform/intelligence/goals/", {"metric": "x", "target": "1"}, format="json").status_code == 400
    assert client(root).put("/api/billing/platform/intelligence/goals/", {"metric": "mrr", "target": "-5"}, format="json").status_code == 400
    assert PlatformGoal.objects.count() == 1


def test_export_xlsx_csv_and_formula_injection(root):
    mk("=HYPERLINK(1)", "professional")
    from apps.core.models import AuditLog
    r = client(root).get("/api/billing/platform/intelligence/export/?fmt=csv")
    assert r.status_code == 200 and "'=HYPERLINK" in r.content.decode("utf-8-sig")
    r = client(root).get("/api/billing/platform/intelligence/export/")
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Empresas", "Indicadores"] and wb["Empresas"]["A2"].value.startswith("'=")
    assert AuditLog.objects.filter(action="platform.intelligence_export").count() == 2


def test_chat_uses_aggregates_only_and_is_audited(root, settings):
    from apps.core.models import AuditLog
    mk("Cliente X", "professional")
    settings.AI_ALLOW_MOCK = True
    settings.WTX_AI_ENABLED = False
    r = client(root).post("/api/billing/platform/intelligence/chat/", {"question": "Como está o MRR?"}, format="json")
    assert r.status_code == 200 and r.json()["answer"]
    assert AuditLog.objects.filter(action="platform.intelligence_chat").exists()
    assert "root@wtx.com" not in intelligence.snapshot_text() and "<dados>" not in intelligence.snapshot_text()
    assert client(root).post("/api/billing/platform/intelligence/chat/", {"question": "x"}, format="json").status_code == 400


def test_chat_503_without_ai(root, settings):
    settings.AI_ALLOW_MOCK = False
    settings.WTX_AI_ENABLED = False
    r = client(root).post("/api/billing/platform/intelligence/chat/", {"question": "Como vai?"}, format="json")
    assert r.status_code == 503
