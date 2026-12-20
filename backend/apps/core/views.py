from django.db import connection
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsAnyCompanyMember


class HealthView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = []

    def get(self, request):
        if request.query_params.get("deep"):
            # Verificação completa (usada pelo acordar das 5h): confirma que o banco responde, o que também o acorda no Neon.
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
            except Exception:
                return Response({"status": "database_unavailable"}, status=503)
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


class OnboardingView(APIView):
    """Checklist de primeiros passos da empresa, calculado a partir dos dados reais (nada é guardado)."""

    permission_classes = [IsAnyCompanyMember]

    def get(self, request):
        from apps.accounts.models import User
        from apps.ai.models import Execution
        from apps.crm.models import Contact
        from apps.scheduling.models import Service
        from apps.sites.models import Site

        company = request.user.company
        if company is None:
            return Response({"steps": [], "done": 0, "total": 0})
        steps = [
            {"id": "contact", "title": "Cadastre seu primeiro cliente", "hint": "Comece pelo contato de alguém que já compra de você.",
             "path": "/clientes", "done": Contact.objects.filter(company=company).exists()},
            {"id": "ai", "title": "Converse com o assistente de IA", "hint": "Peça, por exemplo, um resumo do seu funil de vendas.",
             "path": "/ai-chat", "done": Execution.objects.filter(company=company).exists()},
            {"id": "site", "title": "Crie o site da sua empresa", "hint": "A IA monta um rascunho; você revisa antes de publicar.",
             "path": "/meu-site", "done": Site.objects.filter(company=company).exists()},
            {"id": "service", "title": "Cadastre um serviço na agenda", "hint": "Assim seus clientes já podem ser agendados.",
             "path": "/agendamentos", "done": Service.objects.filter(company=company).exists()},
            {"id": "team", "title": "Convide sua equipe", "hint": "Adicione quem vai usar o sistema com você.",
             "path": "/configuracoes", "done": User.objects.filter(company=company, is_active=True).count() > 1},
        ]
        return Response({"steps": steps, "done": sum(s["done"] for s in steps), "total": len(steps)})
