import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from rest_framework.test import APIClient

from apps.accounts import google_auth
from apps.accounts.models import Company, Role, User
from apps.core.testing import PASSWORD, make_company, make_user

pytestmark = pytest.mark.django_db

CLIENT_ID = "123-abc.apps.googleusercontent.com"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJwkClient:
    """Faz o papel das chaves públicas do Google: devolve a chave de teste (a assinatura continua sendo conferida de verdade)."""

    error = None

    def get_signing_key_from_jwt(self, token):
        if self.error:
            raise self.error
        return type("Key", (), {"key": KEY.public_key()})()


@pytest.fixture(autouse=True)
def google(settings, monkeypatch):
    settings.GOOGLE_CLIENT_ID = CLIENT_ID
    fake = FakeJwkClient()
    monkeypatch.setattr(google_auth, "_jwk_client", fake)
    return fake


def credential(key=KEY, **overrides):
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "1100",
        "email": "maria@gmail.com",
        "email_verified": True,
        "name": "Maria Silva",
        "given_name": "Maria",
        "family_name": "Silva",
        "iat": now,
        "exp": now + 600,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm="RS256")


def sign_in(token=None, **extra):
    body = {"credential": token if token is not None else credential(), "accept_terms": True, **extra}
    return APIClient().post("/api/auth/google/", body, format="json")


# ---------- configuração ----------

def test_config_entrega_o_client_id_ou_null(settings):
    assert APIClient().get("/api/auth/google/config/").data == {"client_id": CLIENT_ID}
    settings.GOOGLE_CLIENT_ID = ""
    assert APIClient().get("/api/auth/google/config/").data == {"client_id": None}


def test_sem_client_id_o_login_com_google_fica_indisponivel(settings):
    settings.GOOGLE_CLIENT_ID = ""
    assert sign_in().status_code == 503


# ---------- conta nova ----------

def test_primeiro_acesso_cria_empresa_em_teste_e_ja_confirma_o_email():
    response = sign_in()
    assert response.status_code == 201 and response.data["created"] is True
    user = User.objects.get(email="maria@gmail.com")
    assert user.role == Role.ADMIN and user.email_verified is True and user.google_sub == "1100"
    assert user.first_name == "Maria" and user.last_name == "Silva"
    assert user.company.name == "Maria Silva"
    assert not user.has_usable_password()
    assert user.company.subscription.status == "trialing"
    assert response.data["user"]["email_verified"] is True

    # o token devolvido funciona de verdade na API
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    assert client.get("/api/auth/me/").data["email"] == "maria@gmail.com"


def test_nome_da_empresa_informado_no_cadastro_e_usado():
    sign_in(company_name="Padaria do Bairro")
    assert User.objects.get(email="maria@gmail.com").company.name == "Padaria do Bairro"


def test_segundo_acesso_entra_na_mesma_conta_sem_criar_outra():
    first = sign_in()
    second = sign_in()
    assert second.status_code == 200 and second.data["created"] is False
    assert second.data["user"]["id"] == first.data["user"]["id"]
    assert Company.objects.count() == 1 and User.objects.count() == 1


def test_conta_criada_pelo_google_nao_entra_com_senha():
    sign_in()
    response = APIClient().post("/api/auth/login/", {"email": "maria@gmail.com", "password": PASSWORD}, format="json")
    assert response.status_code == 401


def test_depois_de_vinculada_a_conta_e_achada_pelo_sub_mesmo_com_email_novo_no_google():
    first = sign_in()
    second = sign_in(credential(email="maria.nova@gmail.com"))
    assert second.status_code == 200 and second.data["user"]["id"] == first.data["user"]["id"]
    assert User.objects.count() == 1


# ---------- conta existente ----------

def test_vincula_a_conta_existente_com_email_ja_confirmado():
    existing = make_user(make_company("Acme"), "maria@gmail.com", Role.STAFF)
    response = sign_in()
    assert response.status_code == 200 and response.data["created"] is False
    assert response.data["user"]["id"] == existing.pk
    existing.refresh_from_db()
    assert existing.google_sub == "1100" and existing.has_usable_password()  # a senha antiga continua valendo
    assert Company.objects.count() == 1


def test_nao_vincula_conta_com_email_nao_confirmado():
    """Impede o sequestro: alguém cadastrou o e-mail da vítima com uma senha que só ele conhece."""
    squatter = make_user(make_company("Golpe"), "maria@gmail.com", Role.ADMIN, email_verified=False)
    response = sign_in()
    assert response.status_code == 403 and "ainda não foi confirmada" in response.data["detail"]
    squatter.refresh_from_db()
    assert squatter.google_sub is None
    assert "access" not in response.data


def test_email_ja_vinculado_a_outra_conta_google_e_recusado():
    make_user(make_company("Acme"), "maria@gmail.com", google_sub="999")
    assert sign_in().status_code == 403


def test_super_admin_da_plataforma_nao_entra_pelo_google():
    User.objects.create_superuser(email="maria@gmail.com", password=PASSWORD)
    assert sign_in().status_code == 403


def test_usuario_desativado_e_empresa_suspensa_sao_recusados():
    off = make_user(make_company("A"), "maria@gmail.com")
    User.objects.filter(pk=off.pk).update(is_active=False)
    assert sign_in().status_code == 403

    User.objects.filter(pk=off.pk).update(is_active=True)
    Company.objects.filter(pk=off.company_id).update(is_active=False)
    assert sign_in().status_code == 403


# ---------- token inválido ----------

@pytest.mark.parametrize(
    "token",
    [
        pytest.param(lambda: credential(aud="outro-site.apps.googleusercontent.com"), id="destinatario-errado"),
        pytest.param(lambda: credential(iss="https://evil.example.com"), id="emissor-errado"),
        pytest.param(lambda: credential(exp=int(time.time()) - 3600, iat=int(time.time()) - 7200), id="expirado"),
        pytest.param(lambda: credential(key=OTHER_KEY), id="assinatura-falsa"),
        pytest.param(lambda: credential(sub=None), id="sem-sub"),
        pytest.param(lambda: credential(email_verified=False), id="email-nao-confirmado-pelo-google"),
        pytest.param(lambda: credential(email=None), id="sem-email"),
        pytest.param(lambda: "isso.nao.e-um-jwt", id="lixo"),
        pytest.param(lambda: jwt.encode({"aud": CLIENT_ID, "sub": "1", "iss": "accounts.google.com"}, "x", algorithm="HS256"), id="sem-exp"),
    ],
)
def test_token_invalido_e_recusado_e_nao_cria_nada(token):
    response = sign_in(token())
    assert response.status_code == 400
    assert not User.objects.exists() and not Company.objects.exists()


@pytest.mark.parametrize("value", [None, "", 123, ["x"], "x" * 5000])
def test_credencial_ausente_ou_malformada(value):
    response = APIClient().post("/api/auth/google/", {"credential": value}, format="json")
    assert response.status_code == 400


def _forged_hs256(secret: bytes, claims: dict) -> str:
    """Monta o JWT à mão: o PyJWT se recusa a assinar HS256 com uma chave pública, mas um atacante não usa o PyJWT."""
    import base64
    import hashlib
    import hmac
    import json

    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    head = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = b64(json.dumps(claims).encode())
    signature = hmac.new(secret, f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{b64(signature)}"


def test_confusao_de_algoritmo_hs256_com_a_chave_publica_e_recusada():
    from cryptography.hazmat.primitives import serialization

    public_pem = KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    now = int(time.time())
    claims = {"iss": "accounts.google.com", "aud": CLIENT_ID, "sub": "1", "email": "a@b.com", "email_verified": True, "iat": now, "exp": now + 600}
    assert sign_in(_forged_hs256(public_pem, claims)).status_code == 400
    assert not User.objects.exists()


def test_token_sem_assinatura_alg_none_e_recusado():
    import base64
    import json

    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    now = int(time.time())
    claims = {"iss": "accounts.google.com", "aud": CLIENT_ID, "sub": "1", "email": "a@b.com", "email_verified": True, "iat": now, "exp": now + 600}
    unsigned = f"{b64(json.dumps({'alg': 'none', 'typ': 'JWT'}).encode())}.{b64(json.dumps(claims).encode())}."
    assert sign_in(unsigned).status_code == 400
    assert not User.objects.exists()


def test_email_confirmado_como_texto_true_tambem_vale():
    assert sign_in(credential(email_verified="true")).status_code == 201


def test_google_fora_do_ar_responde_503(google):
    google.error = jwt.PyJWKClientConnectionError("sem rede")
    assert sign_in().status_code == 503
    assert not User.objects.exists()
