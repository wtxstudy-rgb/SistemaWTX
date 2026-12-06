import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings
from cryptography.fernet import Fernet
from rest_framework.test import APIClient

from apps.accounts.models import Company
from apps.core import crypto
from apps.core.models import TenantQuerySet


def test_health_is_public():
    assert APIClient().get("/api/core/health/").status_code == 200


def test_encrypt_roundtrip_and_ciphertext_differs():
    key = Fernet.generate_key().decode()
    with override_settings(CREDENTIALS_ENCRYPTION_KEY=key):
        token = crypto.encrypt_secret("sk-test-123")
        assert token != "sk-test-123"
        assert crypto.decrypt_secret(token) == "sk-test-123"


def test_encrypt_requires_key():
    with override_settings(CREDENTIALS_ENCRYPTION_KEY=""):
        with pytest.raises(ImproperlyConfigured):
            crypto.encrypt_secret("x")


def test_wrong_key_fails_to_decrypt():
    with override_settings(CREDENTIALS_ENCRYPTION_KEY=Fernet.generate_key().decode()):
        token = crypto.encrypt_secret("segredo")
    with override_settings(CREDENTIALS_ENCRYPTION_KEY=Fernet.generate_key().decode()):
        with pytest.raises(ValueError):
            crypto.decrypt_secret(token)


@pytest.mark.django_db
def test_for_company_none_returns_empty():
    # Sem empresa no contexto, nunca devolve dados.
    assert list(TenantQuerySet(model=Company).for_company(None)) == []
