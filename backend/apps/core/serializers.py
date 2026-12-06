from rest_framework import serializers


class TenantPrimaryKeyField(serializers.PrimaryKeyRelatedField):
    """Chave estrangeira restrita à empresa do usuário autenticado.

    Impede que um cliente da API referencie (e, assim, descubra ou vincule) registros de outra empresa:
    um id de outra empresa é tratado como inexistente.
    """

    def get_queryset(self):
        queryset = super().get_queryset()
        request = self.context.get("request")
        company = getattr(getattr(request, "user", None), "company", None)
        if company is None:
            return queryset.none()
        if hasattr(queryset, "for_company"):
            return queryset.for_company(company)
        return queryset.filter(company=company)
