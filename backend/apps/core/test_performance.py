"""Trava os ganhos de desempenho: limites de consultas e resultados idênticos aos de antes."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.hashers import Argon2PasswordHasher, check_password, make_password
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.crm.models import Contact, Stage
from apps.core.testing import PASSWORD, make_company, make_user


@pytest.fixture
def api(db):
    company = make_company("Perf Co")
    user = make_user(company, "perf@p.test", Role.ADMIN)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(user)
    c.company, c.user = company, user
    return c


def _fill(api, per_stage=30):
    contacts = []
    for stage, _ in Stage.choices:
        for i in range(per_stage):
            contacts.append(Contact(company=api.company, name=f"{stage}-{i}", stage=stage, deal_value=Decimal("100.50")))
    Contact.objects.bulk_create(contacts)


def test_board_uses_two_queries_regardless_of_data_size(api, django_assert_max_num_queries):
    _fill(api, 30)
    with django_assert_max_num_queries(4):  # 2 do quadro + autenticação/plano; antes eram 3 por etapa (>18)
        r = api.get("/api/crm/contacts/board/")
    assert r.status_code == 200
    cols = {c["stage"]: c for c in r.data["columns"]}
    assert len(cols) == len(Stage.choices)
    for stage, _ in Stage.choices:
        assert cols[stage]["count"] == 30 and cols[stage]["total_value"] == "3015.00"
        assert len(cols[stage]["contacts"]) == 30


def test_board_limits_each_column_to_most_recent(api, settings):
    from apps.crm import views

    _fill(api, 5)
    now = timezone.now()
    for i, c in enumerate(Contact.objects.filter(company=api.company, stage=Stage.choices[0][0]).order_by("id")):
        Contact.objects.filter(pk=c.pk).update(stage_changed_at=now - timedelta(days=10 - i), name=f"ordem-{i}")
    old = views.BOARD_LIMIT_PER_STAGE
    views.BOARD_LIMIT_PER_STAGE = 2
    try:
        col = next(c for c in api.get("/api/crm/contacts/board/").data["columns"] if c["stage"] == Stage.choices[0][0])
    finally:
        views.BOARD_LIMIT_PER_STAGE = old
    assert col["count"] == 5  # a contagem continua real
    assert [c["name"] for c in col["contacts"]] == ["ordem-4", "ordem-3"]  # os mais recentes primeiro


def test_dashboard_query_budget_and_values(api, django_assert_max_num_queries):
    _fill(api, 10)
    Contact.objects.filter(company=api.company, stage=Stage.WON).update(won_at=timezone.now())
    with django_assert_max_num_queries(10):  # antes: 14
        r = api.get("/api/dashboard/")
    assert r.status_code == 200
    k = r.data["kpis"]
    total = 10 * len(Stage.choices)
    assert k["total_contacts"] == total and k["new_leads"] == total
    assert k["sales"] == 10 and k["revenue"] == "1005.00"
    assert k["conversion_rate"] == round(10 / total, 4)


def test_ensure_default_plans_is_cheap_when_plans_exist(db, django_assert_max_num_queries):
    from apps.billing.services import ensure_default_plans

    ensure_default_plans()
    with django_assert_max_num_queries(2):
        ensure_default_plans()


def test_new_argon2_parameters_and_old_hashes_still_work(db):
    old = Argon2PasswordHasher()
    legacy = old.encode(PASSWORD, old.salt())
    assert check_password(PASSWORD, legacy)  # hash criado com os parâmetros antigos continua válido
    assert "m=19456,t=2,p=1" in make_password(PASSWORD)


def test_legacy_hash_is_upgraded_on_login(db):
    user = make_user(make_company("Upg"), "upg@u.test", Role.ADMIN)
    legacy = Argon2PasswordHasher().encode(PASSWORD, Argon2PasswordHasher().salt())
    User.objects.filter(pk=user.pk).update(password=legacy)
    r = APIClient(HTTP_HOST="localhost").post("/api/auth/login/", {"email": "upg@u.test", "password": PASSWORD}, format="json")
    assert r.status_code == 200
    assert "m=19456,t=2,p=1" in User.objects.get(pk=user.pk).password  # regravado com o custo menor
