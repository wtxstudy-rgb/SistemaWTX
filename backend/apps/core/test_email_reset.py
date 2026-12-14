import re

import httpx
import pytest
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from rest_framework.test import APIClient

from apps.accounts.models import Company, User
from apps.core.email_backends import BrevoEmailBackend


@pytest.fixture
def user(db):
    c = Company.objects.create(name="E Co", slug="e-co")
    return User.objects.create_user(email="ana@e.com", password="Senha-Antiga-123!", company=c, role="admin")


def test_full_reset_flow_with_derived_url_and_login(user, settings):
    settings.PASSWORD_RESET_FRONTEND_URL = ""
    settings.CORS_ALLOWED_ORIGINS = ["http://localhost:5173", "https://app.wtx.com"]
    c = APIClient()
    r = c.post("/api/auth/password-reset/", {"email": "ANA@e.com"}, format="json")
    assert r.status_code == 200 and len(mail.outbox) == 1
    link = re.search(r"https://app\.wtx\.com/recuperar-senha#uid=([^&]+)&token=(\S+)", mail.outbox[0].body)
    assert link, mail.outbox[0].body
    uid, token = link.groups()
    new = "Nova-Senha-Forte-456!"
    assert c.post("/api/auth/password-reset/confirm/", {"uid": uid, "token": token, "password": new}, format="json").status_code == 200
    assert c.post("/api/auth/password-reset/confirm/", {"uid": uid, "token": token, "password": "Outra-Senha-789!x"}, format="json").status_code == 400  # uso único
    assert c.post("/api/auth/login/", {"email": "ana@e.com", "password": new}, format="json").status_code == 200
    assert c.post("/api/auth/login/", {"email": "ana@e.com", "password": "Senha-Antiga-123!"}, format="json").status_code == 401


def test_unknown_email_same_response_no_mail(db):
    r = APIClient().post("/api/auth/password-reset/", {"email": "naoexiste@x.com"}, format="json")
    assert r.status_code == 200 and len(mail.outbox) == 0


class FakeResp:
    def __init__(self, code, text=""):
        self.status_code, self.text = code, text


def test_brevo_backend_sends_payload(settings, monkeypatch):
    settings.BREVO_API_KEY = "k-test"
    seen = {}
    monkeypatch.setattr(httpx, "post", lambda url, json, headers, timeout: seen.update(url=url, json=json, headers=headers) or FakeResp(201))
    from django.core.mail import EmailMessage
    n = BrevoEmailBackend().send_messages([EmailMessage("Assunto", "Corpo", "WTX Intelligence <no-reply@wtx.com>", ["a@b.com"])])
    assert n == 1 and seen["url"].endswith("/v3/smtp/email") and seen["headers"]["api-key"] == "k-test"
    assert seen["json"]["sender"] == {"email": "no-reply@wtx.com", "name": "WTX Intelligence"}
    assert seen["json"]["to"] == [{"email": "a@b.com"}] and seen["json"]["textContent"] == "Corpo"


def test_brevo_backend_errors(settings, monkeypatch):
    from django.core.mail import EmailMessage
    msg = EmailMessage("a", "b", "x@y.com", ["a@b.com"])
    settings.BREVO_API_KEY = ""
    with pytest.raises(ImproperlyConfigured):
        BrevoEmailBackend().send_messages([msg])
    assert BrevoEmailBackend(fail_silently=True).send_messages([msg]) == 0
    settings.BREVO_API_KEY = "k"
    monkeypatch.setattr(httpx, "post", lambda *a, **k: FakeResp(401, '{"message":"Key not found"}'))
    with pytest.raises(RuntimeError, match="401"):
        BrevoEmailBackend().send_messages([msg])
    assert BrevoEmailBackend(fail_silently=True).send_messages([msg]) == 0


def test_email_test_endpoint_platform_admin_only(user, settings):
    root = User.objects.create_user(email="root@w.com", password="Xx12345678!z", is_platform_admin=True)
    c = APIClient()
    c.force_authenticate(user)
    assert c.post("/api/auth/email-test/").status_code == 403
    c.force_authenticate(root)
    r = c.post("/api/auth/email-test/")
    assert r.status_code == 200 and r.json()["ok"] is True and mail.outbox[-1].to == ["root@w.com"]


def test_onboarding_checklist_reflects_real_data(user):
    from apps.crm.models import Contact
    c = APIClient()
    c.force_authenticate(user)
    r = c.get("/api/core/onboarding/").json()
    assert r["total"] == 5 and r["done"] == 0
    Contact.objects.create(company=user.company, name="Maria")
    r = c.get("/api/core/onboarding/").json()
    assert r["done"] == 1 and next(s for s in r["steps"] if s["id"] == "contact")["done"] is True
    assert APIClient().get("/api/core/onboarding/").status_code == 401
