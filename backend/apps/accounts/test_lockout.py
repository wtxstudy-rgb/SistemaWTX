import pytest
from django.core import mail
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts import lockout
from apps.core.models import AuditLog
from apps.core.testing import PASSWORD as GOOD, make_company, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clean(monkeypatch, settings):
    cache.clear()
    monkeypatch.setattr(lockout, "LOCK_THRESHOLD", 3)
    # o limite por IP (10/min) é outra camada; aqui isolamos o bloqueio por conta
    rates = dict(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], login="1000/min")
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": rates}
    from rest_framework.throttling import ScopedRateThrottle
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", rates)
    yield
    cache.clear()


def _login(email, password):
    return APIClient().post("/api/auth/login/", {"email": email, "password": password}, format="json")


def _user(email="dono@x.test"):
    return make_user(make_company(f"Bloq {email}"), email)


def test_bloqueia_apos_limite_mesmo_com_senha_certa():
    _user()
    assert [_login("dono@x.test", "errada").status_code for _ in range(3)] == [401, 401, 401]
    r = _login("dono@x.test", GOOD)
    assert r.status_code == 429 and r.json()["code"] == "account_locked"
    assert int(r["Retry-After"]) > 0 and "minuto" in r.json()["detail"]
    assert AuditLog.objects.filter(action="auth.login_locked").exists()


def test_dono_recebe_um_aviso_por_email_ao_bloquear():
    _user()
    for _ in range(6):
        _login("dono@x.test", "Chute-secreto-99")
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["dono@x.test"]
    assert "Chute-secreto-99" not in mail.outbox[0].body


def test_email_inexistente_bloqueia_igual_e_nao_envia_nada():
    for _ in range(3):
        _login("ninguem@x.test", "errada")
    r = _login("ninguem@x.test", "errada")
    assert r.status_code == 429 and not mail.outbox  # mesma resposta de uma conta real: não revela cadastros


def test_login_certo_zera_a_contagem():
    _user()
    _login("dono@x.test", "errada"); _login("dono@x.test", "errada")
    assert _login("dono@x.test", GOOD).status_code == 200
    _login("dono@x.test", "errada"); _login("dono@x.test", "errada")
    assert _login("dono@x.test", GOOD).status_code == 200  # 2+2 falhas separadas por um sucesso não bloqueiam


def test_bloqueio_expira(monkeypatch):
    import time as real_time
    _user()
    for _ in range(3):
        _login("dono@x.test", "errada")
    assert _login("dono@x.test", GOOD).status_code == 429
    cache.set(lockout._lock_key("dono@x.test"), real_time.time() - 1, 60)  # o prazo passou
    cache.delete(lockout._fail_key("dono@x.test"))
    assert _login("dono@x.test", GOOD).status_code == 200


def test_bloqueio_e_por_conta_e_nao_afeta_outras():
    _user("a@x.test"); _user("b@x.test")
    for _ in range(3):
        _login("a@x.test", "errada")
    assert _login("a@x.test", GOOD).status_code == 429
    assert _login("b@x.test", GOOD).status_code == 200


def test_maiusculas_e_espacos_contam_como_o_mesmo_email():
    _user()
    for e in ("DONO@x.test", " dono@x.test", "Dono@X.test"):
        _login(e, "errada")
    assert _login("dono@x.test", GOOD).status_code == 429
