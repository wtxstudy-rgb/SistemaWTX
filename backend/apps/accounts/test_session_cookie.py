import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.testing import PASSWORD, make_company, make_user

COOKIE = {"HTTP_X_WTX_SESSION": "cookie"}
ORIGIN_OK = {"HTTP_ORIGIN": "http://localhost:5173"}


@pytest.fixture
def user(db):
    return make_user(make_company("Cookie Co"), "c@c.test", Role.ADMIN)


def login(client, **extra):
    return client.post("/api/auth/login/", {"email": "c@c.test", "password": PASSWORD}, format="json", **extra)


def test_legacy_client_is_unchanged(user):
    r = login(APIClient())
    assert r.status_code == 200 and r.data["refresh"] and "wtx_rt" not in r.cookies


def test_cookie_login_sets_httponly_cookie_and_keeps_body_refresh_by_default(user):
    r = login(APIClient(), **COOKIE, **ORIGIN_OK)
    c = r.cookies["wtx_rt"]
    assert c["httponly"] and c["path"] == "/api/auth/" and c.value == r.data["refresh"]
    assert c["samesite"] == "Lax"  # DEBUG; em produção o padrão é None+Secure (Render: front e API em sites diferentes)


def test_cookie_only_mode_hides_refresh_from_javascript(user, settings):
    settings.REFRESH_COOKIE_ONLY = True
    r = login(APIClient(), **COOKIE, **ORIGIN_OK)
    assert "refresh" not in r.data and r.cookies["wtx_rt"].value and r.data["access"]


def test_page_reload_restores_session_from_cookie(user, settings):
    settings.REFRESH_COOKIE_ONLY = True
    c = APIClient()
    login(c, **COOKIE, **ORIGIN_OK)
    fresh = APIClient()  # F5: o JavaScript perdeu tudo, só o cookie do navegador resta
    fresh.cookies = c.cookies
    r = fresh.post("/api/auth/refresh/", {}, format="json", **COOKIE, **ORIGIN_OK)
    assert r.status_code == 200 and r.data["access"] and "refresh" not in r.data
    assert r.cookies["wtx_rt"].value  # refresh rotacionado, de novo só no cookie
    me = APIClient()
    me.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    assert me.get("/api/auth/me/").data["email"] == "c@c.test"


def test_cookie_is_ignored_without_custom_header_csrf(user):
    c = APIClient()
    login(c, **COOKIE, **ORIGIN_OK)
    r = c.post("/api/auth/refresh/", {}, format="json", **ORIGIN_OK)  # sem X-WTX-Session: tentativa cross-site simples
    assert r.status_code in (400, 401)


def test_cookie_is_ignored_from_a_foreign_origin(user):
    c = APIClient()
    login(c, **COOKIE, **ORIGIN_OK)
    r = c.post("/api/auth/refresh/", {}, format="json", **COOKIE, HTTP_ORIGIN="https://evil.example")
    assert r.status_code in (400, 401)


def test_rotation_blacklists_old_refresh_and_updates_cookie(user):
    c = APIClient()
    first = login(c, **COOKIE, **ORIGIN_OK).data["refresh"]
    r = c.post("/api/auth/refresh/", {"refresh": first}, format="json", **COOKIE, **ORIGIN_OK)
    assert r.status_code == 200 and r.cookies["wtx_rt"].value == r.data["refresh"] != first
    replay = APIClient().post("/api/auth/refresh/", {"refresh": first}, format="json")
    assert replay.status_code == 401


def test_logout_blacklists_cookie_token_and_clears_cookie(user):
    c = APIClient()
    r = login(c, **COOKIE, **ORIGIN_OK)
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    out = c.post("/api/auth/logout/", {}, format="json", **COOKIE, **ORIGIN_OK)
    assert out.status_code == 204 and out.cookies["wtx_rt"]["max-age"] == 0
    again = APIClient()
    again.cookies = c.cookies
    assert again.post("/api/auth/refresh/", {"refresh": r.data["refresh"]}, format="json").status_code == 401


def test_invalid_cookie_is_cleared_with_401(user):
    c = APIClient()
    c.cookies["wtx_rt"] = "lixo"
    r = c.post("/api/auth/refresh/", {}, format="json", **COOKIE, **ORIGIN_OK)
    assert r.status_code == 401 and r.cookies["wtx_rt"]["max-age"] == 0


def test_cors_allows_credentials_only_for_listed_origins(user):
    ok = APIClient().options("/api/auth/refresh/", HTTP_ORIGIN="http://localhost:5173",
                             HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST", HTTP_ACCESS_CONTROL_REQUEST_HEADERS="x-wtx-session")
    assert ok["Access-Control-Allow-Credentials"] == "true" and "x-wtx-session" in ok["Access-Control-Allow-Headers"]
    bad = APIClient().options("/api/auth/refresh/", HTTP_ORIGIN="https://evil.example",
                              HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST", HTTP_ACCESS_CONTROL_REQUEST_HEADERS="x-wtx-session")
    assert "Access-Control-Allow-Origin" not in bad


def test_admin_password_change_revokes_target_sessions(user):
    victim = make_user(user.company, "v@c.test", Role.STAFF)
    vc = APIClient()
    refresh = vc.post("/api/auth/login/", {"email": "v@c.test", "password": PASSWORD}, format="json").data["refresh"]
    admin = APIClient()
    admin.force_authenticate(user)
    assert admin.patch(f"/api/auth/users/{victim.pk}/", {"password": "Outra-Senha-Forte-777!"}, format="json").status_code == 200
    assert APIClient().post("/api/auth/refresh/", {"refresh": refresh}, format="json").status_code == 401


def test_deactivated_user_loses_sessions_and_cannot_refresh(user):
    victim = make_user(user.company, "d@c.test", Role.STAFF)
    refresh = APIClient().post("/api/auth/login/", {"email": "d@c.test", "password": PASSWORD}, format="json").data["refresh"]
    admin = APIClient()
    admin.force_authenticate(user)
    assert admin.delete(f"/api/auth/users/{victim.pk}/").status_code == 204
    assert APIClient().post("/api/auth/refresh/", {"refresh": refresh}, format="json").status_code == 401
    assert User.objects.get(pk=victim.pk).is_active is False


def test_role_change_revokes_sessions(user):
    victim = make_user(user.company, "r@c.test", Role.STAFF)
    refresh = APIClient().post("/api/auth/login/", {"email": "r@c.test", "password": PASSWORD}, format="json").data["refresh"]
    admin = APIClient()
    admin.force_authenticate(user)
    assert admin.patch(f"/api/auth/users/{victim.pk}/", {"role": "viewer"}, format="json").status_code == 200
    assert APIClient().post("/api/auth/refresh/", {"refresh": refresh}, format="json").status_code == 401
