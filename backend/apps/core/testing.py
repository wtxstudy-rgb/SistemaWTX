"""Helpers compartilhados pelos testes das apps."""
from rest_framework.test import APIClient

from apps.accounts.models import Company, Role, User
from apps.billing.models import Plan, Subscription, SubscriptionStatus
from apps.billing.services import ensure_default_plans

PASSWORD = "Senha-Forte-123"


def make_company(name="Empresa", plan="professional", active=True, subscribed=True):
    ensure_default_plans()
    company = Company.objects.create(name=name, slug=Company.unique_slug(name), is_active=active)
    if subscribed:
        Subscription.objects.create(
            company=company, plan=Plan.objects.get(code=plan), status=SubscriptionStatus.ACTIVE
        )
    return company


def make_user(company, email, role=Role.ADMIN, **extra):
    extra.setdefault("email_verified", True)  # nos testes, quem não pede o contrário já confirmou o e-mail
    return User.objects.create_user(email=email, password=PASSWORD, company=company, role=role, **extra)


def client_for(user):
    """APIClient autenticado como o usuário, sem passar pelo endpoint de login."""
    client = APIClient()
    client.force_authenticate(user=user)
    return client
