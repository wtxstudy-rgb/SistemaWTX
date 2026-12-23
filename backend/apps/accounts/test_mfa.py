import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts import mfa
from apps.accounts.models import User
from apps.core.models import AuditLog
from apps.core.testing import PASSWORD, client_for, make_company, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clean(settings, monkeypatch):
    from cryptography.fernet import Fernet
    settings.CREDENTIALS_ENCRYPTION_KEY = Fernet.generate_key().decode()
    cache.clear()
    rates = dict(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], login="1000/min")
    from rest_framework.throttling import ScopedRateThrottle
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", rates)
    yield
    cache.clear()


def _user(email="mfa@x.test"):
    return make_user(make_company(f"MFA {email}"), email)


def _enable(user):
    """Liga o MFA pelo fluxo real (setup + enable) e devolve (segredo, códigos de recuperação)."""
    c = client_for(user)
    secret = c.post("/api/auth/mfa/setup/", {"password": PASSWORD}, format="json").json()["secret"]
    codes = c.post("/api/auth/mfa/enable/", {"code": mfa.code_at(secret)}, format="json").json()["recovery_codes"]
    user.refresh_from_db()
    return secret, codes


def _login(email, password=PASSWORD):
    return APIClient().post("/api/auth/login/", {"email": email, "password": password}, format="json")


def _second_step(token, code):
    return APIClient().post("/api/auth/login/mfa/", {"mfa_token": token, "code": code}, format="json")


# ---- TOTP (vetores do RFC 6238, SHA-1, segredo "12345678901234567890")
def test_totp_bate_com_os_vetores_do_rfc_6238():
    import base64
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert mfa.code_at(secret, 59) == "287082"
    assert mfa.code_at(secret, 1111111109) == "081804"
    assert mfa.code_at(secret, 2000000000) == "279037"


def test_codigo_nao_pode_ser_reutilizado():
    user = _user(); secret, _ = _enable(user)
    code = mfa.code_at(secret)
    user.totp_last_step = 0; user.save()
    assert mfa.verify_totp(user, code) is True
    assert mfa.verify_totp(user, code) is False


def test_segredo_fica_criptografado_no_banco():
    user = _user(); secret, _ = _enable(user)
    assert secret not in user.totp_secret_enc and secret not in str(user.recovery_codes)


# ---- ativação
def test_setup_exige_a_senha_atual():
    user = _user()
    r = client_for(user).post("/api/auth/mfa/setup/", {"password": "errada"}, format="json")
    assert r.status_code == 400
    assert client_for(user).post("/api/auth/mfa/setup/", {}, format="json").status_code == 400


def test_so_liga_com_codigo_valido_e_mostra_8_codigos_de_recuperacao():
    user = _user()
    c = client_for(user)
    c.post("/api/auth/mfa/setup/", {"password": PASSWORD}, format="json")
    assert c.post("/api/auth/mfa/enable/", {"code": "000000"}, format="json").status_code == 400
    user.refresh_from_db(); assert not user.totp_enabled
    secret, codes = _enable(user)
    assert user.totp_enabled and len(codes) == 8 and len(user.recovery_codes) == 8
    assert AuditLog.objects.filter(action="auth.mfa_enabled").exists()


# ---- login em dois passos
def test_login_sem_mfa_continua_igual():
    user = _user("normal@x.test")
    r = _login("normal@x.test")
    assert r.status_code == 200 and "access" in r.json() and r.json()["user"]["mfa_enabled"] is False


def test_senha_certa_com_mfa_nao_emite_tokens_so_o_token_de_verificacao():
    user = _user(); _enable(user)
    r = _login("mfa@x.test")
    body = r.json()
    assert r.status_code == 200 and body["mfa_required"] is True and "access" not in body and "refresh" not in body
    assert "wtx_rt" not in r.cookies


def test_segundo_passo_com_codigo_certo_entra():
    user = _user(); secret, _ = _enable(user)
    token = _login("mfa@x.test").json()["mfa_token"]
    user.totp_last_step = 0; user.save()
    r = _second_step(token, mfa.code_at(secret))
    assert r.status_code == 200 and r.json()["access"] and r.json()["user"]["email"] == "mfa@x.test"
    assert AuditLog.objects.filter(action="auth.login", metadata__method="mfa").exists()


def test_segundo_passo_com_codigo_errado_ou_token_falso_nao_entra():
    user = _user(); _enable(user)
    token = _login("mfa@x.test").json()["mfa_token"]
    assert _second_step(token, "123456").status_code == 401
    assert _second_step("lixo", "123456").status_code == 401
    assert _second_step("", "").status_code == 401


def test_codigo_de_recuperacao_entra_uma_unica_vez():
    user = _user(); _, codes = _enable(user)
    token = _login("mfa@x.test").json()["mfa_token"]
    assert _second_step(token, codes[0]).status_code == 200
    token2 = _login("mfa@x.test").json()["mfa_token"]
    assert _second_step(token2, codes[0]).status_code == 401
    assert _second_step(token2, codes[1].upper().replace("-", " ")).status_code == 200  # formato tolerante


def test_trocar_a_senha_invalida_o_token_de_verificacao_pendente():
    user = _user(); secret, _ = _enable(user)
    token = _login("mfa@x.test").json()["mfa_token"]
    user.set_password("Outra-Senha-Forte-987"); user.save()
    user.totp_last_step = 0; user.save()
    assert _second_step(token, mfa.code_at(secret)).status_code == 401


def test_tentativas_de_codigo_sao_limitadas_mesmo_apos_acertar_a_senha_varias_vezes():
    user = _user(); secret, _ = _enable(user)
    for _ in range(5):
        token = _login("mfa@x.test").json()["mfa_token"]  # a senha certa NÃO zera o contador do código
        assert _second_step(token, "000000").status_code == 401
    token = _login("mfa@x.test").json()["mfa_token"]
    user.totp_last_step = 0; user.save()
    r = _second_step(token, mfa.code_at(secret))
    assert r.status_code == 429 and r.json()["code"] == "account_locked"


def test_conta_suspensa_nao_conclui_o_segundo_passo():
    user = _user(); secret, _ = _enable(user)
    token = _login("mfa@x.test").json()["mfa_token"]
    user.company.is_active = False; user.company.save()
    user.totp_last_step = 0; user.save()
    assert _second_step(token, mfa.code_at(secret)).status_code == 401


# ---- desligar / novos códigos
def test_desligar_exige_senha_e_codigo():
    user = _user(); secret, _ = _enable(user)
    c = client_for(user)
    assert c.post("/api/auth/mfa/disable/", {"password": "errada", "code": mfa.code_at(secret, 9e9)}, format="json").status_code == 400
    assert c.post("/api/auth/mfa/disable/", {"password": PASSWORD, "code": "111111"}, format="json").status_code == 400
    user.refresh_from_db(); assert user.totp_enabled
    user.totp_last_step = 0; user.save()
    assert c.post("/api/auth/mfa/disable/", {"password": PASSWORD, "code": mfa.code_at(secret)}, format="json").status_code == 204
    user.refresh_from_db()
    assert not user.totp_enabled and user.totp_secret_enc == "" and user.recovery_codes == []
    assert "access" in _login("mfa@x.test").json()


def test_novos_codigos_de_recuperacao_invalidam_os_antigos():
    user = _user(); secret, old = _enable(user)
    user.totp_last_step = 0; user.save()
    r = client_for(user).post("/api/auth/mfa/recovery-codes/", {"password": PASSWORD, "code": mfa.code_at(secret)}, format="json")
    new = r.json()["recovery_codes"]
    assert r.status_code == 200 and len(new) == 8 and not set(new) & set(old)
    token = _login("mfa@x.test").json()["mfa_token"]
    assert _second_step(token, old[0]).status_code == 401
    assert _second_step(token, new[0]).status_code == 200


def test_endpoints_de_gestao_exigem_login():
    for path in ("setup", "enable", "disable", "recovery-codes"):
        assert APIClient().post(f"/api/auth/mfa/{path}/", {}, format="json").status_code == 401


def test_segredo_nunca_aparece_nas_respostas_de_perfil_nem_na_exportacao():
    user = _user(); secret, codes = _enable(user)
    c = client_for(user)
    blob = c.get("/api/auth/me/").content.decode() + c.get("/api/auth/me/export/").content.decode()
    assert secret not in blob and user.totp_secret_enc not in blob and codes[0] not in blob


# ---- Google
def test_login_google_de_quem_tem_mfa_tambem_pede_o_codigo(monkeypatch, settings):
    from apps.accounts import google_auth
    settings.GOOGLE_CLIENT_ID = "cid"
    user = _user("g@x.test"); user.google_sub = "sub-1"; user.save(); _enable(user)
    monkeypatch.setattr(google_auth, "verify_credential", lambda c: {"email": "g@x.test", "email_verified": True, "sub": "sub-1"})
    r = APIClient().post("/api/auth/google/", {"credential": "abc"}, format="json")
    assert r.status_code == 200 and r.json()["mfa_required"] is True and "access" not in r.json()


def test_sem_chave_de_criptografia_o_setup_responde_503_e_nao_quebra(settings):
    settings.CREDENTIALS_ENCRYPTION_KEY = ""
    user = _user("semchave@x.test")
    r = client_for(user).post("/api/auth/mfa/setup/", {"password": PASSWORD}, format="json")
    assert r.status_code == 503
    user.refresh_from_db(); assert not user.totp_enabled
