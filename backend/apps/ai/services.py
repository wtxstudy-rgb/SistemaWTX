from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import Count, Sum
from django.utils import timezone

from apps.core.crypto import decrypt_secret, encrypt_secret

from .agents import AGENT_ORDER
from .models import AgentConfig, AgentRun, AISettings, ProviderCredential
from .providers import REAL_PROVIDERS, Provider, get_provider


class LimitExceeded(Exception):
    """Limite de uso atingido. `hard` = limite do plano/custo (nem a resposta final pode ser gerada)."""

    def __init__(self, message: str, hard: bool = True):
        super().__init__(message)
        self.hard = hard


@dataclass
class Candidate:
    provider: Provider
    api_key: str
    model: str
    credential_id: int | None


# ---------- configuração ----------

def get_ai_settings(company) -> AISettings:
    return AISettings.objects.get_or_create(company=company)[0]


def ensure_agent_configs(company) -> dict[str, AgentConfig]:
    existing = {a.code: a for a in AgentConfig.objects.for_company(company)}
    missing = [AgentConfig(company=company, code=code) for code in AGENT_ORDER if code not in existing]
    if missing:
        AgentConfig.objects.bulk_create(missing, ignore_conflicts=True)
        existing = {a.code: a for a in AgentConfig.objects.for_company(company)}
    return existing


def set_api_key(credential: ProviderCredential, api_key: str) -> None:
    api_key = api_key.strip()
    credential.api_key_encrypted = encrypt_secret(api_key)
    credential.key_hint = api_key[-4:]
    credential.last_status = "untested"
    credential.last_error = ""


def platform_candidates() -> list[Candidate]:
    """Provedores da própria WTX (chaves do servidor). Vazio quando a IA da WTX está desligada ou sem chave."""
    if not settings.WTX_AI_ENABLED:
        return []
    out: list[Candidate] = []
    for code in settings.WTX_AI_PROVIDER_ORDER:
        provider = REAL_PROVIDERS.get(code)
        key = settings.WTX_AI_KEYS.get(code, "")
        if provider and key:
            out.append(Candidate(provider, key, settings.WTX_AI_MODELS.get(code) or provider.default_model, None))
    return out


def candidates_for(company, agent_cfg: AgentConfig | None = None) -> list[Candidate]:
    """Provedores a tentar, em ordem: o preferido do agente primeiro, depois os demais por prioridade (fallback).

    O provedor simulado só entra quando permitido nas configurações do servidor e quando não há provedor real
    configurado, ou quando o agente o escolhe explicitamente. Assim, o fallback nunca devolve uma resposta fictícia
    no lugar de uma real.
    """
    preferred = agent_cfg.provider if agent_cfg else ""
    credentials = (
        ProviderCredential.objects.for_company(company).filter(is_enabled=True).exclude(api_key_encrypted="")
    )
    credentials = sorted(
        (c for c in credentials if c.provider in REAL_PROVIDERS),
        key=lambda c: (c.provider != preferred, c.priority, c.id),
    )
    result: list[Candidate] = []
    for credential in credentials:
        provider = REAL_PROVIDERS[credential.provider]
        try:
            key = decrypt_secret(credential.api_key_encrypted)
        except ValueError:
            continue
        own_model = agent_cfg.model if agent_cfg and credential.provider == preferred else ""
        model = own_model or credential.default_model or provider.default_model
        result.append(Candidate(provider, key, model, credential.id))

    # IA da WTX: só para quem paga (assinatura ativa; o período de teste não usa a chave da plataforma).
    # Entra depois das chaves da própria empresa, como reserva. O uso conta na franquia do plano.
    if is_paying(company) and can_use_platform_ai(company):
        plan = plan_for(company)
        limit = plan.max_model_weight if plan else 0
        from apps.billing.tokens import weight_for

        result.extend(c for c in platform_candidates() if weight_for(c.provider.code, c.model) <= limit)

    if settings.AI_ALLOW_MOCK:
        mock_model = (agent_cfg.model if agent_cfg and preferred == "mock" and agent_cfg.model else "") or "wtx-mock-1"
        mock = Candidate(get_provider("mock"), "", mock_model, None)
        if preferred == "mock":
            result.insert(0, mock)
        elif not result:
            result.append(mock)
    return result


# ---------- plano, uso e limites ----------

def plan_for(company):
    subscription = getattr(company, "subscription", None)
    if subscription is None or not subscription.is_valid:
        return None
    return subscription.plan


def is_paying(company) -> bool:
    from apps.billing.models import SubscriptionStatus

    subscription = getattr(company, "subscription", None)
    return bool(subscription and subscription.is_valid and subscription.status == SubscriptionStatus.ACTIVE)


def can_use_platform_ai(company) -> bool:
    """A IA da WTX só roda enquanto a carteira de tokens tem saldo."""
    from apps.billing.tokens import can_use_platform

    return can_use_platform(company)


def has_own_key(company) -> bool:
    return ProviderCredential.objects.for_company(company).filter(is_enabled=True).exclude(api_key_encrypted="").exists()


def has_ai_access(company) -> bool:
    plan = plan_for(company)
    return bool(plan and plan.ai_monthly_token_limit > 0)


def has_multi_agent(company) -> bool:
    plan = plan_for(company)
    return bool(plan and plan.features.get("multi_agent"))


def month_start():
    today = timezone.localdate().replace(day=1)
    return timezone.make_aware(datetime.combine(today, datetime.min.time()), timezone.get_current_timezone())


def usage_totals(company, since=None) -> dict:
    qs = AgentRun.objects.for_company(company).filter(created_at__gte=since or month_start())
    agg = qs.aggregate(i=Sum("input_tokens"), o=Sum("output_tokens"), c=Sum("cost_usd"), n=Count("id"))
    unknown = qs.filter(cost_known=False, status="completed").count()
    return {
        "input_tokens": agg["i"] or 0,
        "output_tokens": agg["o"] or 0,
        "tokens": (agg["i"] or 0) + (agg["o"] or 0),
        "cost_usd": agg["c"] or Decimal("0"),
        "calls": agg["n"] or 0,
        "calls_without_price": unknown,
    }


def check_monthly_limits(company) -> None:
    plan = plan_for(company)
    if plan is None or plan.ai_monthly_token_limit <= 0:
        raise LimitExceeded("O plano da empresa não inclui inteligência artificial.")
    used = usage_totals(company)
    from apps.billing.tokens import balance

    # Quem tem chave própria não depende dos tokens da WTX; os demais precisam de saldo na carteira.
    if balance(company) <= 0 and not has_own_key(company):
        raise LimitExceeded("A franquia de tokens de IA do plano acabou. Compre um pacote extra ou faça upgrade na página de planos.")
    cost_limit = get_ai_settings(company).monthly_cost_limit_usd
    if cost_limit is not None and used["cost_usd"] >= cost_limit:
        raise LimitExceeded("O limite mensal de custo de IA configurado foi atingido.")


def daily_usage(company, days: int):
    since = timezone.make_aware(
        datetime.combine(timezone.localdate() - timedelta(days=days - 1), datetime.min.time()),
        timezone.get_current_timezone(),
    )
    from django.db.models.functions import TruncDate

    rows = (
        AgentRun.objects.for_company(company)
        .filter(created_at__gte=since)
        .annotate(day=TruncDate("created_at", tzinfo=timezone.get_current_timezone()))
        .values("day")
        .annotate(tokens=Sum("input_tokens") + Sum("output_tokens"), cost=Sum("cost_usd"))
    )
    return since, {r["day"]: r for r in rows}


# ---------- dados do negócio (somente agregados, somente com autorização) ----------

def business_snapshot(company) -> str:
    """Indicadores agregados do CRM. Nunca inclui nomes, e-mails, telefones ou observações de clientes."""
    from apps.crm.models import Contact, Stage
    from apps.scheduling.models import ACTIVE_STATUSES, Appointment

    now = timezone.now()
    since = now - timedelta(days=30)
    contacts = Contact.objects.for_company(company)
    stages = {r["stage"]: r["n"] for r in contacts.values("stage").annotate(n=Count("id"))}
    won = contacts.filter(won_at__gte=since, stage=Stage.WON)
    revenue = won.aggregate(t=Sum("deal_value"))["t"] or 0
    created = contacts.filter(created_at__gte=since).count()
    upcoming = Appointment.objects.for_company(company).filter(
        start__gt=now, start__lte=now + timedelta(days=7), status__in=ACTIVE_STATUSES
    ).count()
    funnel = ", ".join(f"{label}: {stages.get(value, 0)}" for value, label in Stage.choices)
    return (
        "Indicadores agregados da empresa (únicos dados reais disponíveis; sem dados pessoais). "
        "Não invente nada além disto:\n"
        f"- Contatos no total: {contacts.count()}\n"
        f"- Funil atual: {funnel}\n"
        f"- Novos contatos nos últimos 30 dias: {created}\n"
        f"- Vendas concluídas nos últimos 30 dias: {won.count()} (receita registrada: R$ {revenue:.2f})\n"
        f"- Agendamentos ativos nos próximos 7 dias: {upcoming}"
    )
