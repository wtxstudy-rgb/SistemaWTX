from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.accounts.models import Role
from apps.core.testing import client_for, make_company, make_user
from apps.crm.models import Contact, Interaction
from apps.scheduling.models import Appointment, Professional, Service


@pytest.fixture
def world(db):
    a, b = make_company("A"), make_company("B")
    return {"a": a, "b": b, "user_a": make_user(a, "u@a.com", Role.VIEWER), "user_b": make_user(b, "u@b.com", Role.VIEWER)}


def ago(days):
    return timezone.now() - timedelta(days=days)


def make_contact(company, name, created_days_ago=0, **extra):
    c = Contact.objects.create(company=company, name=name, **extra)
    Contact.objects.filter(pk=c.pk).update(created_at=ago(created_days_ago))
    c.refresh_from_db()
    return c


def get(world, **params):
    qs = "&".join(f"{k}={v}" for k, v in params.items())
    return client_for(world["user_a"]).get(f"/api/dashboard/?{qs}")


def test_empty_company_returns_zeros_and_null_rate_not_invented_numbers(world):
    data = get(world).data
    k = data["kpis"]
    assert (k["total_customers"], k["new_leads"], k["sales"], k["appointments"]) == (0, 0, 0, 0)
    assert k["revenue"] == "0.00" and k["conversion_rate"] is None
    assert k["support_conversations"] == 0
    assert len(data["series"]) == 30
    assert all(p["count"] == 0 for p in data["pipeline"])
    assert data["recent_activity"] == []


def test_kpis_reflect_real_data_in_period(world):
    a = world["a"]
    make_contact(a, "novo1", created_days_ago=1)
    make_contact(a, "novo2", created_days_ago=3)
    make_contact(a, "antigo", created_days_ago=60)  # fora do período de 30 dias
    sold = make_contact(a, "vendido", created_days_ago=5, deal_value=1000)
    sold.move_to("won")
    older_sale = make_contact(a, "venda antiga", created_days_ago=90, deal_value=500)
    older_sale.move_to("won")
    Contact.objects.filter(pk=older_sale.pk).update(won_at=ago(50))
    make_contact(a, "cliente direto", created_days_ago=2, kind="customer", stage="won")

    k = get(world, days=30).data["kpis"]
    assert k["new_leads"] == 4  # novo1, novo2, vendido, cliente direto
    assert k["sales"] == 1
    assert Decimal(k["revenue"]) == Decimal("1000")
    assert k["total_customers"] == 3  # vendido, venda antiga, cliente direto
    assert k["total_contacts"] == 6
    # Dos 4 criados no período, apenas "vendido" virou venda no funil.
    assert k["conversion_rate"] == 0.25


def test_period_changes_results(world):
    make_contact(world["a"], "a", created_days_ago=2)
    make_contact(world["a"], "b", created_days_ago=20)
    assert get(world, days=7).data["kpis"]["new_leads"] == 1
    assert get(world, days=30).data["kpis"]["new_leads"] == 2


def test_series_counts_per_day(world):
    make_contact(world["a"], "x", created_days_ago=0)
    make_contact(world["a"], "y", created_days_ago=0)
    series = get(world, days=7).data["series"]
    assert len(series) == 7
    assert series[-1]["date"] == timezone.localdate().isoformat()
    assert sum(p["new_leads"] for p in series) == 2


def test_pipeline_counts_and_values_by_stage(world):
    make_contact(world["a"], "n", deal_value=100)
    p = make_contact(world["a"], "p", deal_value=250)
    p.move_to("proposal_sent")
    pipeline = {s["stage"]: s for s in get(world).data["pipeline"]}
    assert pipeline["new"]["count"] == 1 and pipeline["new"]["value"] == "100.00"
    assert pipeline["proposal_sent"]["count"] == 1 and pipeline["proposal_sent"]["value"] == "250.00"


def test_appointments_count_excludes_canceled_and_future(world):
    a = world["a"]
    svc = Service.objects.create(company=a, name="S", duration_minutes=30)
    pro = Professional.objects.create(company=a, name="P")

    def appt(delta, status="scheduled"):
        start = timezone.now() + delta
        return Appointment.objects.create(company=a, service=svc, professional=pro, start=start, end=start + timedelta(minutes=30), status=status)

    appt(-timedelta(days=2), "completed")
    appt(-timedelta(days=1), "canceled")
    appt(timedelta(days=2))
    k = get(world).data["kpis"]
    assert k["appointments"] == 1
    assert k["upcoming_appointments"] == 1


def test_dashboard_never_includes_other_company_data(world):
    sold = make_contact(world["b"], "do B", deal_value=99999)
    sold.move_to("won")
    Interaction.objects.create(company=world["b"], contact=sold, content="segredo do B")
    data = get(world).data
    assert data["kpis"]["sales"] == 0 and data["kpis"]["total_contacts"] == 0
    assert data["kpis"]["revenue"] == "0.00"
    assert data["recent_activity"] == []


def test_recent_activity_orders_newest_first(world):
    c = make_contact(world["a"], "Cliente", created_days_ago=2)
    Interaction.objects.create(company=world["a"], contact=c, content="ligação feita", type="call")
    activity = get(world).data["recent_activity"]
    assert activity[0]["type"] == "interaction" and activity[0]["contact"] == "Cliente"
    assert activity[1]["type"] == "contact"


@pytest.mark.parametrize("days", ["0", "366", "abc", "-3"])
def test_invalid_days_rejected(world, days):
    assert get(world, days=days).status_code == 400


def test_requires_dashboard_feature(db):
    user = make_user(make_company("Sem plano", subscribed=False), "x@x.com")
    assert client_for(user).get("/api/dashboard/").status_code == 403


def test_requires_authentication(db):
    from rest_framework.test import APIClient

    assert APIClient().get("/api/dashboard/").status_code == 401


def test_support_conversations_counts_only_company_conversations_with_recent_messages(world):
    from datetime import timedelta

    from django.utils import timezone

    from apps.phase4.models import Conversation

    now = timezone.now()
    Conversation.objects.create(company=world["user_a"].company, wa_id="5561900000001", last_message_at=now)
    Conversation.objects.create(company=world["user_a"].company, wa_id="5561900000002", last_message_at=now - timedelta(days=60))
    Conversation.objects.create(company=world["user_b"].company, wa_id="5561900000003", last_message_at=now)
    assert get(world, days=30).data["kpis"]["support_conversations"] == 1
