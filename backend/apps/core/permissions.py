from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission

# Hierarquia de papéis: quanto maior o número, maior o poder dentro da empresa.
ROLE_LEVEL = {"viewer": 1, "staff": 2, "manager": 3, "admin": 4}


def role_level(user):
    return ROLE_LEVEL.get(getattr(user, "role", ""), 0)


EMAIL_NOT_VERIFIED = "Confirme seu e-mail para usar este recurso. Enviamos um link de confirmação para o endereço cadastrado."


def email_is_verified(user) -> bool:
    return bool(user and user.is_authenticated and (user.email_verified or user.is_platform_admin))


class EmailVerified(BasePermission):
    """Trava recursos que gastam tokens de IA ou convidam pessoas até o usuário confirmar o e-mail."""

    message = EMAIL_NOT_VERIFIED

    def has_permission(self, request, view):
        return email_is_verified(request.user)


def require_verified_email(user):
    """Para quando a regra vale só em parte de uma rota (ex.: gerar site com IA, mas não com o modelo pronto)."""
    if not email_is_verified(user):
        raise PermissionDenied(EMAIL_NOT_VERIFIED)


class IsPlatformAdmin(BasePermission):
    """Somente superadministradores da WTX."""

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_platform_admin)


class HasCompany(BasePermission):
    """Usuário autenticado vinculado a uma empresa ativa."""

    message = "Usuário sem empresa ativa."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        company = getattr(user, "company", None)
        return bool(company and company.is_active)


class MinRole(BasePermission):
    """Exige papel mínimo na empresa. Subclasse com `min_role`. Visualizador só lê."""

    min_role = "viewer"

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and getattr(user, "company_id", None)):
            return False
        if not user.company.is_active:
            return False
        if role_level(user) < ROLE_LEVEL[self.min_role]:
            return False
        if user.role == "viewer" and request.method not in SAFE_METHODS:
            return False
        return True


def min_role(role):
    return type(f"MinRole_{role}", (MinRole,), {"min_role": role})


def plan_feature(feature):
    """Exige que o plano vigente da empresa inclua o recurso (ex.: 'scheduling')."""

    class HasPlanFeature(BasePermission):
        message = "O plano da sua empresa não inclui este recurso ou a assinatura não está ativa."

        def has_permission(self, request, view):
            company = getattr(request.user, "company", None)
            subscription = getattr(company, "subscription", None) if company else None
            return bool(subscription and subscription.is_valid and subscription.plan.features.get(feature))

    HasPlanFeature.__name__ = f"HasPlanFeature_{feature}"
    return HasPlanFeature


IsCompanyAdmin = min_role("admin")
IsManagerOrAbove = min_role("manager")
IsStaffOrAbove = min_role("staff")
IsAnyCompanyMember = min_role("viewer")
