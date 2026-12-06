from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsAnyCompanyMember


class HealthView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = []

    def get(self, request):
        return Response({"status": "ok", "service": "wtx-intelligence"})


class ContextView(APIView):
    """Contexto do tenant atual: útil para o frontend montar o menu conforme papel e plano."""

    permission_classes = [IsAnyCompanyMember]

    def get(self, request):
        company = request.user.company
        subscription = getattr(company, "subscription", None)
        return Response(
            {
                "company": {"id": company.id, "name": company.name, "slug": company.slug},
                "role": request.user.role,
                "plan": subscription.plan.code if subscription and subscription.is_valid else None,
            }
        )
