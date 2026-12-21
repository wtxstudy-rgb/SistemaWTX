"""Direitos do titular: exportar dados, exportar dados da empresa e excluir conta."""
import json

import pytest
from rest_framework.test import APIClient

from apps.ai.models import Conversation, Message
from apps.core.audit import AuditLog
from apps.core.testing import PASSWORD, client_for, make_company, make_user
from apps.crm.models import Contact

from .models import Company, Role, User

pytestmark = pytest.mark.django_db


def body(res):
    return json.loads(res.content)


def test_my_export_has_profile_audit_and_ai_conversations():
    company = make_company("Acme")
    user = make_user(company, "dono@acme.com")
    user.accept_terms()
    AuditLog.objects.create(user=user, company=company, action="auth.login", ip_address="203.0.113.9")
    conv = Conversation.objects.create(company=company, user=user)
    Message.objects.create(company=company, conversation=conv, role="user", content="Oi")
    other = make_user(company, "outro@acme.com", role=Role.STAFF)
    AuditLog.objects.create(user=other, company=company, action="auth.login")

    res = client_for(user).get("/api/auth/me/export/")
    assert res.status_code == 200 and "attachment" in res["Content-Disposition"] and res["Cache-Control"] == "no-store"
    data = body(res)
    assert data["perfil"]["email"] == "dono@acme.com" and data["perfil"]["termos_aceitos"]["versao"]
    assert {a["action"] for a in data["registro_de_acessos_e_acoes"]} >= {"auth.login"}
    assert all(a["action"] != "x" for a in data["registro_de_acessos_e_acoes"]) and len(data["registro_de_acessos_e_acoes"]) >= 1
    assert data["conversas_com_a_ia"][0]["mensagens"][0]["texto"] == "Oi"
    assert "outro@acme.com" not in json.dumps(data)
    assert "password" not in json.dumps(data).lower()


def test_exports_require_login():
    for url in ("/api/auth/me/export/", "/api/auth/company/export/"):
        assert APIClient().get(url).status_code in (401, 403)


def test_company_export_is_admin_only_and_tenant_scoped():
    mine, theirs = make_company("A"), make_company("B")
    admin, staff = make_user(mine, "a@a.com"), make_user(mine, "s@a.com", role=Role.STAFF)
    Contact.objects.create(company=mine, name="Minha cliente")
    Contact.objects.create(company=theirs, name="Cliente de outra empresa")
    assert client_for(staff).get("/api/auth/company/export/").status_code == 403
    res = client_for(admin).get("/api/auth/company/export/")
    assert res.status_code == 200
    text = res.content.decode()
    assert "Minha cliente" in text and "Cliente de outra empresa" not in text
    assert "embedding" not in text


def _wallet_with_history(company):
    """Carteira com extrato: o extrato aponta para a carteira com PROTECT, o que travava a exclusão da empresa."""
    from apps.billing.models import TokenTransaction, TokenWallet

    wallet = TokenWallet.objects.create(company=company)
    TokenTransaction.objects.create(wallet=wallet, **_tx_fields())
    return wallet


def _appointment(company):
    from datetime import timedelta

    from django.utils import timezone

    from apps.scheduling.models import Appointment, Professional, Service

    service = Service.objects.create(company=company, name="Consulta")
    pro = Professional.objects.create(company=company, name="Dra. Ana")
    now = timezone.now()
    return Appointment.objects.create(company=company, service=service, professional=pro, start=now, end=now + timedelta(minutes=30))


def _tx_fields():
    from apps.billing.models import TokenTransaction

    values = {}
    for f in TokenTransaction._meta.fields:
        if f.primary_key or f.name == "wallet" or f.has_default() or f.null or f.blank or f.auto_created or getattr(f, "auto_now_add", False):
            continue
        if f.choices:
            values[f.name] = f.choices[0][0]
        elif f.get_internal_type() in ("BigIntegerField", "IntegerField", "PositiveBigIntegerField", "PositiveIntegerField"):
            values[f.name] = 1
        elif f.get_internal_type() == "CharField":
            values[f.name] = "x"
    return values


def delete(user, **payload):
    return client_for(user).post("/api/auth/me/delete/", payload, format="json")


def test_delete_needs_matching_email_and_password():
    company = make_company("A")
    user = make_user(company, "u@a.com")
    make_user(company, "adm@a.com")
    assert delete(user, password=PASSWORD).status_code == 400
    assert delete(user, confirm_email="u@a.com", password="errada").status_code == 400
    assert delete(user, confirm_email="outro@a.com", password=PASSWORD).status_code == 400
    user.refresh_from_db()
    assert user.is_active and user.email == "u@a.com"


def test_member_is_anonymized_and_company_stays():
    company = make_company("A")
    admin = make_user(company, "adm@a.com")
    user = make_user(company, "u@a.com", role=Role.STAFF, first_name="Ana")
    conv = Conversation.objects.create(company=company, user=user)
    res = delete(user, confirm_email="U@a.com", password=PASSWORD)
    assert res.status_code == 204
    user.refresh_from_db()
    assert not user.is_active and user.email.endswith("@excluido.invalid") and user.first_name == ""
    assert not user.has_usable_password() and user.google_sub is None
    assert not Conversation.objects.filter(pk=conv.pk).exists()
    assert Company.objects.filter(pk=company.pk).exists() and User.objects.filter(pk=admin.pk).exists()
    assert AuditLog.objects.filter(action="privacy.account_deleted").exists()
    assert APIClient().post("/api/auth/login/", {"email": "u@a.com", "password": PASSWORD}, format="json").status_code == 401


def test_sole_admin_with_other_users_must_hand_over_first():
    company = make_company("A")
    admin = make_user(company, "adm@a.com")
    make_user(company, "s@a.com", role=Role.STAFF)
    res = delete(admin, confirm_email="adm@a.com", password=PASSWORD)
    assert res.status_code == 409 and User.objects.get(pk=admin.pk).is_active


def test_second_admin_can_leave():
    company = make_company("A")
    a1, a2 = make_user(company, "a1@a.com"), make_user(company, "a2@a.com")
    assert delete(a1, confirm_email="a1@a.com", password=PASSWORD).status_code == 204
    assert User.objects.get(pk=a2.pk).is_active


def test_only_person_must_explicitly_delete_the_company_and_everything_goes():
    company = make_company("Sozinha")
    user = make_user(company, "u@s.com")
    Contact.objects.create(company=company, name="Fulana")
    _wallet_with_history(company)
    _appointment(company)  # agendamento x serviço/profissional se protegem entre si
    res = delete(user, confirm_email="u@s.com", password=PASSWORD)
    assert res.status_code == 409 and res.json()["code"] == "delete_company_required"
    assert Company.objects.filter(pk=company.pk).exists()

    res = delete(user, confirm_email="u@s.com", password=PASSWORD, delete_company=True)
    assert res.status_code == 204
    company.refresh_from_db()
    assert not company.is_active and company.name.startswith("Empresa excluída") and "Sozinha" not in company.name + company.slug
    assert not Contact.objects.filter(company=company).exists()
    from apps.scheduling.models import Appointment, Professional, Service

    assert not (Appointment.objects.filter(company=company).exists() or Service.objects.filter(company=company).exists() or Professional.objects.filter(company=company).exists())
    assert not User.objects.filter(email="u@s.com").exists() and User.objects.get(pk=user.pk).email.endswith("@excluido.invalid")
    assert company.token_wallet.transactions.exists()  # extrato financeiro é mantido
    assert AuditLog.objects.filter(action="privacy.company_deleted").exists()


def test_paid_subscription_is_cancelled_before_company_is_deleted(monkeypatch):
    from apps.billing import mercadopago

    calls = []
    company = make_company("Paga")
    user = make_user(company, "u@p.com")
    sub = company.subscription
    sub.external_subscription_id, sub.status = "pre123", "active"
    sub.save()
    monkeypatch.setattr(mercadopago, "cancel_preapproval", lambda pid: calls.append(pid))
    assert delete(user, confirm_email="u@p.com", password=PASSWORD, delete_company=True).status_code == 204
    company.refresh_from_db()
    assert calls == ["pre123"] and not company.is_active and company.subscription.external_subscription_id == ""


def test_company_is_kept_when_the_subscription_cannot_be_cancelled(monkeypatch):
    from apps.billing import mercadopago

    company = make_company("Paga")
    user = make_user(company, "u@p.com")
    sub = company.subscription
    sub.external_subscription_id, sub.status = "pre123", "active"
    sub.save()

    def boom(pid):
        raise mercadopago.MercadoPagoError("fora do ar")

    monkeypatch.setattr(mercadopago, "cancel_preapproval", boom)
    assert delete(user, confirm_email="u@p.com", password=PASSWORD, delete_company=True).status_code == 502
    assert Company.objects.filter(pk=company.pk).exists() and User.objects.get(pk=user.pk).is_active


def test_google_only_account_confirms_with_email_alone():
    company = make_company("A")
    make_user(company, "adm@a.com")
    user = make_user(company, "g@a.com", role=Role.STAFF, google_sub="123")
    user.set_unusable_password()
    user.save()
    assert delete(user, confirm_email="g@a.com").status_code == 204


def test_platform_admin_cannot_delete_through_the_endpoint():
    admin = User.objects.create_superuser(email="root@wtx.com", password=PASSWORD)
    assert delete(admin, confirm_email="root@wtx.com", password=PASSWORD).status_code == 403
