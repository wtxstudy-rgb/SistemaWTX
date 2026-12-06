from django.db.models import ProtectedError
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS

from .permissions import IsAnyCompanyMember, min_role, plan_feature


class TenantScopedMixin:
    """Mixin para viewsets de modelos `TenantModel`.

    Garante no backend que:
    - toda listagem/consulta é filtrada pela empresa do usuário autenticado;
    - todo registro criado recebe a empresa do usuário (o cliente nunca escolhe a empresa).
    Acessar um objeto de outra empresa resulta em 404, sem vazar sua existência.
    """

    def get_queryset(self):
        qs = super().get_queryset()
        return qs.for_company(self.request.user.company)

    def perform_create(self, serializer):
        serializer.save(company=self.request.user.company)


class RoleActionsMixin:
    """Permissões por ação: leitura para qualquer membro, escrita para `write_role`,
    exclusão para `delete_role`, e (opcionalmente) exigência de recurso do plano."""

    write_role = "staff"
    delete_role = "manager"
    required_feature = None

    def get_permissions(self):
        if self.action == "destroy":
            role_permission = min_role(self.delete_role)
        elif self.request.method in SAFE_METHODS:
            role_permission = IsAnyCompanyMember
        else:
            role_permission = min_role(self.write_role)
        permissions = [role_permission()]
        if self.required_feature:
            permissions.append(plan_feature(self.required_feature)())
        return permissions


class ProtectedDeleteMixin:
    """Converte a falha de exclusão por vínculo (PROTECT) em um erro 400 legível."""

    protected_message = "Este registro possui vínculos e não pode ser excluído."

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise ValidationError(self.protected_message)
