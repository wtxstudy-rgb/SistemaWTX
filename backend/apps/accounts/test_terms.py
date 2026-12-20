"""Aceite dos Termos de Uso e da Política de Privacidade (LGPD): quem aceitou, qual versão e quando."""
import re
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from apps.core.audit import AuditLog
from apps.core.testing import PASSWORD, client_for, make_company, make_user

from .models import User
from .terms import CURRENT_TERMS_VERSION
from .test_google_login import google, sign_in  # noqa: F401  (reutiliza a configuração do Google dos testes)

pytestmark = pytest.mark.django_db

REGISTER = {"company_name": "Acme Ltda", "email": "dono@acme.com", "password": PASSWORD}


def test_register_without_acceptance_is_refused():
    api = APIClient()
    for extra in ({}, {"accept_terms": False}):
        res = api.post("/api/auth/register/", {**REGISTER, **extra}, format="json")
        assert res.status_code == 400 and "accept_terms" in res.json()
    assert not User.objects.filter(email="dono@acme.com").exists()


def test_register_records_version_and_time():
    res = APIClient().post("/api/auth/register/", {**REGISTER, "accept_terms": True}, format="json")
    assert res.status_code == 201 and res.json()["user"]["terms_accepted"] is True
    user = User.objects.get(email="dono@acme.com")
    assert user.terms_version == CURRENT_TERMS_VERSION and user.terms_accepted_at is not None


def test_old_account_must_accept_and_can_do_it_once_logged_in():
    user = make_user(make_company("A"), "velho@a.com")
    api = client_for(user)
    assert api.get("/api/auth/me/").json()["terms_accepted"] is False
    assert api.post("/api/auth/accept-terms/", {}, format="json").status_code == 400
    assert api.post("/api/auth/accept-terms/", {"accept": "yes"}, format="json").status_code == 400
    res = api.post("/api/auth/accept-terms/", {"accept": True}, format="json")
    assert res.status_code == 200 and res.json()["terms_accepted"] is True
    assert AuditLog.objects.filter(action="auth.terms_accepted", user=user).exists()


def test_new_version_asks_everyone_again():
    user = make_user(make_company("A"), "u@a.com")
    user.accept_terms()
    user.terms_version = "0.9"
    user.save()
    assert client_for(user).get("/api/auth/me/").json()["terms_accepted"] is False


def test_accept_terms_requires_login():
    assert APIClient().post("/api/auth/accept-terms/", {"accept": True}, format="json").status_code in (401, 403)


def test_new_google_account_requires_acceptance_but_existing_one_does_not():
    res = sign_in(accept_terms=False)
    assert res.status_code == 400 and res.json()["code"] == "terms_required"
    assert not User.objects.filter(email="maria@gmail.com").exists()

    assert sign_in().status_code == 201
    user = User.objects.get(email="maria@gmail.com")
    assert user.terms_accepted and user.terms_accepted_at is not None

    assert sign_in(accept_terms=False).status_code == 200  # quem já tem conta entra sem marcar de novo


def test_backend_and_frontend_agree_on_the_terms_version():
    legal = Path(__file__).resolve().parents[3] / "frontend" / "src" / "legal.ts"
    if not legal.exists():
        pytest.skip("frontend não está neste checkout")
    version = re.search(r'versao:\s*"([^"]+)"', legal.read_text(encoding="utf-8")).group(1)
    assert version == CURRENT_TERMS_VERSION
