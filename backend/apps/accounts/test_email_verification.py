import re

import pytest
from django.core import mail
from rest_framework.test import APIClient

from apps.accounts import email_verification
from apps.accounts.models import Role, User
from apps.core.testing import PASSWORD, client_for, make_company, make_user

pytestmark = pytest.mark.django_db

LINK = re.compile(r"/confirmar-email#token=(\S+)")


def register(email="dono@acme.com"):
    return APIClient().post(
        "/api/auth/register/", {"company_name": "Acme Ltda", "email": email, "password": PASSWORD, "accept_terms": True}, format="json"
    )


def token_from_outbox(index=-1):
    match = LINK.search(mail.outbox[index].body)
    assert match, mail.outbox[index].body
    return match.group(1)


def unverified_admin(email="u@a.com"):
    return make_user(make_company("A"), email, Role.ADMIN, email_verified=False)


# ---------- cadastro e link ----------

def test_cadastro_envia_link_e_nasce_nao_confirmado(settings):
    settings.PASSWORD_RESET_FRONTEND_URL = "https://app.wtx.com/recuperar-senha"
    response = register()
    assert response.status_code == 201
    assert response.data["user"]["email_verified"] is False
    assert User.objects.get(email="dono@acme.com").email_verified is False
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["dono@acme.com"]
    assert "https://app.wtx.com/confirmar-email#token=" in mail.outbox[0].body


def test_cadastro_nao_falha_se_o_envio_do_email_falhar(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("smtp fora do ar")

    monkeypatch.setattr(email_verification, "send_mail", boom)
    assert register().status_code == 201


def test_confirmar_com_o_link_libera_a_conta_e_e_idempotente():
    register()
    token = token_from_outbox()
    client = APIClient()
    first = client.post("/api/auth/verify-email/", {"token": token}, format="json")
    assert first.status_code == 200
    assert User.objects.get(email="dono@acme.com").email_verified is True
    assert client.post("/api/auth/verify-email/", {"token": token}, format="json").status_code == 200


@pytest.mark.parametrize("token", ["", "lixo", "a.b.c", None, 123])
def test_token_invalido_e_recusado(token):
    response = APIClient().post("/api/auth/verify-email/", {"token": token}, format="json")
    assert response.status_code == 400


def test_token_adulterado_e_recusado():
    register()
    token = token_from_outbox()
    tampered = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
    assert APIClient().post("/api/auth/verify-email/", {"token": tampered}, format="json").status_code == 400
    assert User.objects.get(email="dono@acme.com").email_verified is False


def test_token_expirado_e_recusado(monkeypatch):
    register()
    token = token_from_outbox()
    monkeypatch.setattr(email_verification, "MAX_AGE_SECONDS", -1)
    assert APIClient().post("/api/auth/verify-email/", {"token": token}, format="json").status_code == 400


def test_link_antigo_nao_vale_depois_que_o_email_muda():
    user = unverified_admin()
    token = email_verification.make_token(user)
    User.objects.filter(pk=user.pk).update(email="outro@a.com")
    assert APIClient().post("/api/auth/verify-email/", {"token": token}, format="json").status_code == 400
    assert User.objects.get(pk=user.pk).email_verified is False


def test_usuario_desativado_nao_confirma():
    user = unverified_admin()
    token = email_verification.make_token(user)
    User.objects.filter(pk=user.pk).update(is_active=False)
    assert APIClient().post("/api/auth/verify-email/", {"token": token}, format="json").status_code == 400


# ---------- reenvio ----------

def test_reenvio_exige_login():
    assert APIClient().post("/api/auth/resend-verification/").status_code == 401


def test_reenvio_manda_novo_link_para_quem_nao_confirmou():
    user = unverified_admin()
    response = client_for(user).post("/api/auth/resend-verification/")
    assert response.status_code == 200
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [user.email]
    token = token_from_outbox()
    assert APIClient().post("/api/auth/verify-email/", {"token": token}, format="json").status_code == 200


def test_reenvio_nao_manda_nada_para_quem_ja_confirmou():
    user = make_user(make_company("A"), "ok@a.com")
    assert client_for(user).post("/api/auth/resend-verification/").status_code == 200
    assert len(mail.outbox) == 0


def test_reenvio_tem_limite_de_tentativas():
    client = client_for(unverified_admin())
    codes = [client.post("/api/auth/resend-verification/").status_code for _ in range(7)]
    assert codes[:5] == [200] * 5
    assert codes[5] == 429


def test_reenvio_avisa_quando_o_email_nao_sai(monkeypatch):
    monkeypatch.setattr(email_verification, "send_mail", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    assert client_for(unverified_admin()).post("/api/auth/resend-verification/").status_code == 503


# ---------- o que fica travado até confirmar ----------

def test_ia_fica_travada_ate_confirmar():
    user = unverified_admin()
    response = client_for(user).post("/api/ai/chat/", {"content": "oi"}, format="json")
    assert response.status_code == 403
    assert "Confirme seu e-mail" in response.data["detail"]

    User.objects.filter(pk=user.pk).update(email_verified=True)
    user.refresh_from_db()
    response = client_for(user).post("/api/ai/chat/", {"content": "oi"}, format="json")
    assert "Confirme seu e-mail" not in str(response.data)


def test_convidar_usuario_fica_travado_ate_confirmar():
    admin = unverified_admin()
    body = {"email": "novo@a.com", "password": PASSWORD, "role": "staff"}
    response = client_for(admin).post("/api/auth/users/", body, format="json")
    assert response.status_code == 403 and "Confirme seu e-mail" in response.data["detail"]
    assert not User.objects.filter(email="novo@a.com").exists()


def test_usuario_convidado_por_admin_confirmado_ja_nasce_confirmado():
    admin = make_user(make_company("A"), "adm@a.com")
    body = {"email": "novo@a.com", "password": PASSWORD, "role": "staff"}
    assert client_for(admin).post("/api/auth/users/", body, format="json").status_code == 201
    assert User.objects.get(email="novo@a.com").email_verified is True


def test_trocar_o_email_de_um_usuario_exige_confirmar_de_novo():
    company = make_company("A")
    admin = make_user(company, "adm@a.com")
    staff = make_user(company, "staff@a.com", Role.STAFF)
    response = client_for(admin).patch(f"/api/auth/users/{staff.pk}/", {"email": "trocado@a.com"}, format="json")
    assert response.status_code == 200
    staff.refresh_from_db()
    assert staff.email == "trocado@a.com" and staff.email_verified is False
    assert mail.outbox and mail.outbox[-1].to == ["trocado@a.com"]
    assert response.data["email_verified"] is False


def test_cliente_nao_consegue_se_confirmar_pela_api_de_usuarios():
    company = make_company("A")
    admin = make_user(company, "adm@a.com")
    staff = make_user(company, "staff@a.com", Role.STAFF, email_verified=False)
    client_for(admin).patch(f"/api/auth/users/{staff.pk}/", {"email_verified": True}, format="json")
    staff.refresh_from_db()
    assert staff.email_verified is False


def test_site_com_ia_trava_mas_modelo_pronto_continua_liberado():
    admin = unverified_admin()
    client = client_for(admin)
    ai = client.post("/api/sites/site/generate/", {"mode": "ai", "description": "Padaria do bairro"}, format="json")
    assert ai.status_code == 403 and "Confirme seu e-mail" in ai.data["detail"]
    template = client.post("/api/sites/site/generate/", {"mode": "template", "description": "Padaria do bairro"}, format="json")
    assert template.status_code == 200
    from_chat = client.post("/api/sites/site/from-chat/", {"content": "x" * 50}, format="json")
    assert from_chat.status_code == 403


def test_superadmin_da_plataforma_nunca_fica_travado():
    admin = User.objects.create_superuser(email="root@wtx.com", password=PASSWORD)
    assert admin.email_verified is True


def test_me_informa_se_o_email_esta_confirmado():
    user = unverified_admin()
    assert client_for(user).get("/api/auth/me/").data["email_verified"] is False


def test_renovar_sessao_traz_o_estado_da_confirmacao():
    from rest_framework_simplejwt.tokens import RefreshToken

    user = unverified_admin()
    response = APIClient().post("/api/auth/refresh/", {"refresh": str(RefreshToken.for_user(user))}, format="json")
    assert response.status_code == 200 and response.data["user"]["email_verified"] is False
