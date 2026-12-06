import pytest

from apps.accounts.models import Role
from apps.core.testing import client_for, make_company, make_user


@pytest.fixture(autouse=True)
def ai_settings(settings):
    settings.AI_ALLOW_MOCK = True
    settings.AI_RUN_INLINE = True
    settings.AI_MAX_CALLS_PER_EXECUTION = 12
    settings.AI_MAX_TOKENS_PER_EXECUTION = 60000
    if not getattr(settings, "CREDENTIALS_ENCRYPTION_KEY", ""):
        from cryptography.fernet import Fernet

        settings.CREDENTIALS_ENCRYPTION_KEY = Fernet.generate_key().decode()


@pytest.fixture
def company(db):
    return make_company("Acme", plan="enterprise")


@pytest.fixture
def admin(company):
    return make_user(company, "admin@acme.test", Role.ADMIN)


@pytest.fixture
def api(admin):
    return client_for(admin)


def make_api(company, email, role):
    return client_for(make_user(company, email, role))
