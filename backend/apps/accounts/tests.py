import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Company, Role, User
from apps.billing.services import ensure_default_plans
from apps.core.models import AuditLog

PASSWORD = "Senha-Forte-123"


@pytest.fixture
def api():
    return APIClient()


def make_company(name, active=True):
    return Company.objects.create(name=name, slug=Company.unique_slug(name), is_active=active)


def make_user(company, email, role=Role.ADMIN, **extra):
    extra.setdefault("email_verified", True)  # estes testes não tratam de confirmação de e-mail
    return User.objects.create_user(email=email, password=PASSWORD, company=company, role=role, **extra)


def login(api, email, password=PASSWORD):
    return api.post("/api/auth/login/", {"email": email, "password": password}, format="json")


def auth(api, email):
    token = login(api, email).data["access"]
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


@pytest.mark.django_db
class TestRegisterAndLogin:
    def test_register_creates_company_admin_and_trial(self, api):
        res = api.post(
            "/api/auth/register/",
            {"company_name": "Acme Ltda", "email": "Dono@Acme.com", "password": PASSWORD, "accept_terms": True},
            format="json",
        )
        assert res.status_code == 201
        user = User.objects.get(email="dono@acme.com")
        assert user.role == Role.ADMIN
        assert user.company.name == "Acme Ltda"
        assert user.company.subscription.plan.code == "starter"
        assert user.company.subscription.is_valid
        assert AuditLog.objects.filter(action="company.registered").exists()

    def test_register_rejects_weak_password(self, api):
        res = api.post(
            "/api/auth/register/",
            {"company_name": "Acme", "email": "a@acme.com", "password": "12345678", "accept_terms": True},
            format="json",
        )
        assert res.status_code == 400

    def test_register_rejects_duplicate_email(self, api):
        make_user(make_company("A"), "dup@a.com")
        res = api.post(
            "/api/auth/register/",
            {"company_name": "B", "email": "DUP@a.com", "password": PASSWORD, "accept_terms": True},
            format="json",
        )
        assert res.status_code == 400

    def test_login_ok_returns_tokens_and_user(self, api):
        make_user(make_company("A"), "u@a.com")
        res = login(api, "u@a.com")
        assert res.status_code == 200
        assert {"access", "refresh", "user"} <= set(res.data)
        assert res.data["user"]["role"] == Role.ADMIN
        assert AuditLog.objects.filter(action="auth.login").exists()

    def test_login_wrong_password(self, api):
        make_user(make_company("A"), "u@a.com")
        assert login(api, "u@a.com", "errada").status_code == 401

    def test_suspended_company_cannot_login(self, api):
        make_user(make_company("A", active=False), "u@a.com")
        assert login(api, "u@a.com").status_code == 401

    def test_refresh_and_logout_blacklists_token(self, api):
        make_user(make_company("A"), "u@a.com")
        tokens = login(api, "u@a.com").data
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        assert client.post("/api/auth/logout/", {"refresh": tokens["refresh"]}, format="json").status_code == 204
        assert api.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json").status_code == 401

    def test_login_is_rate_limited(self, api):
        make_user(make_company("A"), "u@a.com")
        codes = [login(api, "u@a.com", "errada").status_code for _ in range(12)]
        assert codes[:10] == [401] * 10
        assert 429 in codes[10:]

    def test_me_requires_authentication(self, api):
        assert api.get("/api/auth/me/").status_code == 401


@pytest.mark.django_db
class TestPermissionsByRole:
    def test_admin_can_manage_users(self, api):
        company = make_company("A")
        make_user(company, "admin@a.com", Role.ADMIN)
        client = auth(api, "admin@a.com")
        res = client.post(
            "/api/auth/users/",
            {"email": "novo@a.com", "password": PASSWORD, "role": "staff"},
            format="json",
        )
        assert res.status_code == 201
        assert User.objects.get(email="novo@a.com").company == company

    @pytest.mark.parametrize("role", [Role.MANAGER, Role.STAFF, Role.VIEWER])
    def test_non_admin_cannot_manage_users(self, api, role):
        make_user(make_company("A"), "u@a.com", role)
        client = auth(api, "u@a.com")
        assert client.get("/api/auth/users/").status_code == 403

    def test_client_cannot_choose_company_on_create(self, api):
        mine, other = make_company("A"), make_company("B")
        make_user(mine, "admin@a.com")
        client = auth(api, "admin@a.com")
        res = client.post(
            "/api/auth/users/",
            {"email": "x@a.com", "password": PASSWORD, "role": "staff", "company": other.id},
            format="json",
        )
        assert res.status_code == 201
        assert User.objects.get(email="x@a.com").company == mine

    def test_admin_cannot_create_platform_admin(self, api):
        make_user(make_company("A"), "admin@a.com")
        client = auth(api, "admin@a.com")
        client.post(
            "/api/auth/users/",
            {"email": "root@a.com", "password": PASSWORD, "role": "staff", "is_platform_admin": True},
            format="json",
        )
        assert not User.objects.get(email="root@a.com").is_platform_admin

    def test_delete_deactivates_instead_of_removing(self, api):
        company = make_company("A")
        make_user(company, "admin@a.com")
        target = make_user(company, "t@a.com", Role.STAFF)
        client = auth(api, "admin@a.com")
        assert client.delete(f"/api/auth/users/{target.id}/").status_code == 204
        target.refresh_from_db()
        assert target.is_active is False

    def test_admin_cannot_deactivate_self(self, api):
        admin = make_user(make_company("A"), "admin@a.com")
        client = auth(api, "admin@a.com")
        assert client.delete(f"/api/auth/users/{admin.id}/").status_code == 400

    def test_viewer_can_read_context_but_not_write_plans(self, api):
        make_user(make_company("A"), "v@a.com", Role.VIEWER)
        ensure_default_plans()
        client = auth(api, "v@a.com")
        assert client.get("/api/core/context/").status_code == 200
        assert client.get("/api/billing/plans/").status_code == 200
        assert client.post("/api/billing/plans/", {"code": "x", "name": "X"}, format="json").status_code == 403

    def test_only_platform_admin_edits_plans(self, api):
        User.objects.create_superuser(email="root@wtx.com", password=PASSWORD)
        ensure_default_plans()
        client = auth(api, "root@wtx.com")
        res = client.post("/api/billing/plans/", {"code": "custom", "name": "Custom", "max_users": 5}, format="json")
        assert res.status_code == 201


@pytest.mark.django_db
class TestSeatLimit:
    def _company_with_limit(self, limit):
        from apps.billing.models import Plan, Subscription

        ensure_default_plans()
        plan = Plan.objects.get(code="starter")
        plan.max_users = limit
        plan.save()
        company = make_company("Limitada")
        Subscription.objects.create(company=company, plan=plan, status="active")
        return company

    def test_cannot_exceed_plan_user_limit(self, api):
        company = self._company_with_limit(2)
        make_user(company, "admin@l.com")
        client = auth(api, "admin@l.com")
        body = {"password": PASSWORD, "role": "staff"}
        assert client.post("/api/auth/users/", {"email": "u2@l.com", **body}, format="json").status_code == 201
        res = client.post("/api/auth/users/", {"email": "u3@l.com", **body}, format="json")
        assert res.status_code == 400
        assert User.objects.filter(company=company).count() == 2

    def test_deactivating_frees_a_seat_and_reactivating_respects_limit(self, api):
        company = self._company_with_limit(2)
        make_user(company, "admin@l.com")
        client = auth(api, "admin@l.com")
        body = {"password": PASSWORD, "role": "staff"}
        u2 = client.post("/api/auth/users/", {"email": "u2@l.com", **body}, format="json").data["id"]
        assert client.delete(f"/api/auth/users/{u2}/").status_code == 204
        assert client.post("/api/auth/users/", {"email": "u3@l.com", **body}, format="json").status_code == 201
        assert client.patch(f"/api/auth/users/{u2}/", {"is_active": True}, format="json").status_code == 400


@pytest.mark.django_db
class TestTenantIsolation:
    def test_user_list_only_shows_own_company(self, api):
        a, b = make_company("A"), make_company("B")
        make_user(a, "admin@a.com")
        make_user(a, "colega@a.com", Role.STAFF)
        make_user(b, "admin@b.com")
        client = auth(api, "admin@a.com")
        emails = {u["email"] for u in client.get("/api/auth/users/").data["results"]}
        assert emails == {"admin@a.com", "colega@a.com"}

    def test_cannot_read_update_or_delete_other_company_user(self, api):
        a, b = make_company("A"), make_company("B")
        make_user(a, "admin@a.com")
        victim = make_user(b, "v@b.com", Role.STAFF)
        client = auth(api, "admin@a.com")
        url = f"/api/auth/users/{victim.id}/"
        assert client.get(url).status_code == 404
        assert client.patch(url, {"role": "viewer"}, format="json").status_code == 404
        assert client.delete(url).status_code == 404
        victim.refresh_from_db()
        assert victim.is_active and victim.role == Role.STAFF

    def test_suspended_company_loses_api_access_with_valid_token(self, api):
        company = make_company("A")
        make_user(company, "admin@a.com")
        client = auth(api, "admin@a.com")
        assert client.get("/api/auth/users/").status_code == 200
        company.is_active = False
        company.save()
        assert client.get("/api/auth/users/").status_code == 403

    def test_platform_admin_has_no_company_and_no_tenant_access(self, api):
        root = User.objects.create_superuser(email="root@wtx.com", password=PASSWORD)
        assert root.company is None
        client = auth(api, "root@wtx.com")
        assert client.get("/api/auth/users/").status_code == 403


# ---- Revisão de segurança (/seguro) ----
@pytest.mark.django_db
def test_limite_de_login_nao_cai_com_x_forwarded_for_forjado():
    from rest_framework.test import APIClient

    c = APIClient()
    codes = [
        c.post("/api/auth/login/", {"email": "a@a.com", "password": "x"}, format="json",
               HTTP_X_FORWARDED_FOR=f"9.9.9.{i}, 203.0.113.9").status_code
        for i in range(14)
    ]
    assert codes[:10] == [401] * 10 and 429 in codes[10:]


@pytest.mark.django_db
def test_login_falho_e_registrado_sem_senha_e_gera_alerta():
    from rest_framework.test import APIClient
    from apps.core.models import AuditLog

    c = APIClient()
    for i in range(5):
        c.post("/api/auth/login/", {"email": "Alvo@a.com", "password": f"segredo{i}"}, format="json")
    logs = AuditLog.objects.filter(action="auth.login_failed")
    assert logs.count() == 5
    assert all(l.metadata == {"email": "a***@a.com"} for l in logs)
    assert AuditLog.objects.filter(action="auth.login_suspicious").count() == 1


@pytest.mark.django_db
def test_nao_deixa_empresa_sem_administrador():
    from rest_framework.test import APIClient

    company = Company.objects.create(name="Solo", slug="solo")
    admin = User.objects.create_user(email="solo@a.com", password="Senha-Forte-12345", company=company, role="admin")
    c = APIClient(); c.force_authenticate(admin)
    r = c.patch(f"/api/auth/users/{admin.id}/", {"role": "staff"}, format="json")
    assert r.status_code == 400
    r = c.patch(f"/api/auth/users/{admin.id}/", {"is_active": False}, format="json")
    assert r.status_code == 400
    admin.refresh_from_db(); assert admin.role == "admin" and admin.is_active


@pytest.mark.django_db
class TestPasswordResetSecurity:
    def test_request_reset_does_not_reveal_if_email_exists(self, api, settings):
        from django.core import mail
        settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
        settings.PASSWORD_RESET_FRONTEND_URL = "https://app.example.com/recuperar-senha"
        settings.DEFAULT_FROM_EMAIL = "no-reply@example.com"
        make_user(make_company("Reset"), "reset@example.com")
        known = api.post("/api/auth/password-reset/", {"email": "reset@example.com"}, format="json")
        unknown = api.post("/api/auth/password-reset/", {"email": "missing@example.com"}, format="json")
        assert known.status_code == unknown.status_code == 200
        assert known.data == unknown.data
        assert len(mail.outbox) == 1
        assert "#uid=" in mail.outbox[0].body and "token=" in mail.outbox[0].body

    def test_reset_token_changes_password_and_cannot_be_reused(self, api):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode
        user = make_user(make_company("Reset"), "reset2@example.com")
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        response = api.post("/api/auth/password-reset/confirm/", {
            "uid": uid, "token": token, "password": "Nova-Senha-Forte-2026!",
        }, format="json")
        assert response.status_code == 200
        user.refresh_from_db()
        assert user.check_password("Nova-Senha-Forte-2026!")
        again = api.post("/api/auth/password-reset/confirm/", {
            "uid": uid, "token": token, "password": "Outra-Senha-Forte-2026!",
        }, format="json")
        assert again.status_code == 400

    def test_reset_rejects_weak_password(self, api):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode
        user = make_user(make_company("Reset"), "reset3@example.com")
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        response = api.post("/api/auth/password-reset/confirm/", {
            "uid": uid, "token": token, "password": "1234567890",
        }, format="json")
        assert response.status_code == 400
