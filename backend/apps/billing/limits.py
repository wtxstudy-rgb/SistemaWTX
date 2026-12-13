"""Limites numéricos dos planos (PLANOS.md). Só bloqueiam a criação de itens novos; nada existente é apagado."""
import time

from django.core.cache import cache
from rest_framework.exceptions import PermissionDenied
from rest_framework.throttling import BaseThrottle

MB = 1024 * 1024


def _plan(company):
    from apps.ai.services import plan_for

    return plan_for(company)


def enforce_contacts(company):
    from apps.crm.models import Contact

    plan = _plan(company)
    if plan is None or plan.max_contacts <= 0:
        return
    if Contact.objects.for_company(company).count() >= plan.max_contacts:
        raise PermissionDenied(f"O plano {plan.name} permite até {plan.max_contacts:,} contatos. Faça upgrade para cadastrar mais.".replace(",", "."))


def knowledge_bytes(company) -> int:
    from apps.phase4.models import KnowledgeDocument

    return sum(len((c or "").encode("utf-8")) for c in KnowledgeDocument.objects.for_company(company).values_list("content", flat=True))


def enforce_knowledge(company, new_text: str):
    plan = _plan(company)
    if plan is None or plan.max_rag_mb <= 0:
        return
    if knowledge_bytes(company) + len((new_text or "").encode("utf-8")) > plan.max_rag_mb * MB:
        raise PermissionDenied(f"A base de conhecimento do plano {plan.name} comporta até {plan.max_rag_mb} MB. Faça upgrade ou remova documentos.")


class PlanRateThrottle(BaseThrottle):
    """Chamadas de IA por minuto, por empresa, conforme o plano (`rate_limit_per_minute`)."""

    def allow_request(self, request, view):
        user = getattr(request, "user", None)
        company = getattr(user, "company", None)
        plan = _plan(company) if company else None
        if plan is None or plan.rate_limit_per_minute <= 0:
            return True
        window = int(time.time() // 60)
        key = f"plan-rate:{company.pk}:{window}"
        cache.add(key, 0, timeout=70)
        try:
            count = cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=70)
            count = 1
        self._wait = 60 - int(time.time() % 60)
        return count <= plan.rate_limit_per_minute

    def wait(self):
        return getattr(self, "_wait", 60)
