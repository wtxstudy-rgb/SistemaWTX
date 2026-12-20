"""Trava o número de consultas ao banco nos caminhos mais usados.

Com o banco em outro servidor, cada consulta a mais é uma ida e volta de rede em TODA chamada: se alguém reintroduzir um
N+1 (ou tirar o `select_related` da autenticação), estes testes quebram.
"""
import pytest
from django.contrib.auth.hashers import Argon2PasswordHasher, check_password, make_password
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.core.testing import PASSWORD, make_company, make_user
from apps.crm.models import Contact, Stage

pytestmark = pytest.mark.django_db


def bearer(user):
    """Cliente que autentica de verdade pelo token JWT (o `client_for` dos outros testes pula essa etapa)."""
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


def test_autenticacao_e_permissoes_custam_uma_unica_consulta():
    user = make_user(make_company("A"), "u@a.com", Role.VIEWER)
    client = bearer(user)  # criar o token grava no banco; isso não faz parte do custo da requisição
    with CaptureQueriesContext(connection) as queries:
        response = client.get("/api/core/context/")
    assert response.status_code == 200
    assert response.data["plan"] == "professional"
    assert len(queries) == 1, [q["sql"] for q in queries]


def test_superadmin_sem_empresa_continua_autenticando():
    admin = User.objects.create_superuser(email="root@wtx.com", password="Senha-Forte-123")
    response = bearer(admin).get("/api/auth/me/")
    assert response.status_code == 200
    assert response.data["is_platform_admin"] is True


def test_usuario_desativado_e_empresa_suspensa_continuam_bloqueados():
    inactive = make_user(make_company("A"), "off@a.com", Role.ADMIN)
    client = bearer(inactive)
    User.objects.filter(pk=inactive.pk).update(is_active=False)
    assert client.get("/api/core/context/").status_code == 401

    suspended = make_user(make_company("B", active=False), "s@b.com", Role.ADMIN)
    assert bearer(suspended).get("/api/core/context/").status_code == 403


def test_dashboard_usa_poucas_consultas():
    company = make_company("A")
    user = make_user(company, "u@a.com", Role.VIEWER)
    for i in range(5):
        Contact.objects.create(company=company, name=f"c{i}")
    client = bearer(user)
    with CaptureQueriesContext(connection) as queries:
        response = client.get("/api/dashboard/?days=30")
    assert response.status_code == 200
    assert response.data["kpis"]["total_contacts"] == 5
    assert len(queries) <= 9, len(queries)


def test_quadro_kanban_usa_duas_consultas_alem_da_autenticacao():
    company = make_company("A")
    user = make_user(company, "u@a.com", Role.VIEWER)
    for stage in (Stage.NEW, Stage.WON, Stage.LOST):
        for i in range(3):
            Contact.objects.create(company=company, name=f"{stage}-{i}", stage=stage)
    client = bearer(user)
    with CaptureQueriesContext(connection) as queries:
        response = client.get("/api/crm/contacts/board/")
    assert response.status_code == 200
    assert len(response.data["columns"]) == len(Stage.choices)
    assert sum(c["count"] for c in response.data["columns"]) == 9
    assert len(queries) == 3, [q["sql"] for q in queries]


def test_renovar_sessao_devolve_o_usuario_junto():
    user = make_user(make_company("A"), "u@a.com", Role.ADMIN)
    refresh = str(RefreshToken.for_user(user))
    response = APIClient().post("/api/auth/refresh/", {"refresh": refresh}, format="json")
    assert response.status_code == 200
    assert response.data["access"]
    assert response.data["user"]["email"] == "u@a.com"
    assert response.data["user"]["company_name"] == "A"


def test_health_is_light_and_deep_checks_database(client, db):
    assert client.get("/api/core/health/").json()["status"] == "ok"
    assert client.get("/api/core/health/?deep=1").json()["status"] == "ok"


def test_health_deep_reports_database_failure(client, db):
    from unittest import mock

    with mock.patch("apps.core.views.connection.cursor", side_effect=RuntimeError("down")):
        response = client.get("/api/core/health/?deep=1")
    assert response.status_code == 503 and response.json()["status"] == "database_unavailable"
    assert client.get("/api/core/health/").status_code == 200  # o modo leve não depende do banco


def test_ensure_default_plans_is_cheap_when_plans_exist(django_assert_max_num_queries):
    from apps.billing.services import ensure_default_plans

    ensure_default_plans()
    with django_assert_max_num_queries(2):
        ensure_default_plans()


def test_new_argon2_parameters_and_old_hashes_still_work():
    old = Argon2PasswordHasher()
    legacy = old.encode(PASSWORD, old.salt())
    assert check_password(PASSWORD, legacy)  # hash criado com os parâmetros antigos continua válido
    assert "m=19456,t=2,p=1" in make_password(PASSWORD)


def test_legacy_hash_is_upgraded_on_login():
    user = make_user(make_company("Upg"), "upg@u.test", Role.ADMIN)
    legacy = Argon2PasswordHasher().encode(PASSWORD, Argon2PasswordHasher().salt())
    User.objects.filter(pk=user.pk).update(password=legacy)
    r = APIClient(HTTP_HOST="localhost").post("/api/auth/login/", {"email": "upg@u.test", "password": PASSWORD}, format="json")
    assert r.status_code == 200
    assert "m=19456,t=2,p=1" in User.objects.get(pk=user.pk).password  # regravado com o custo menor
