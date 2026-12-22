import pytest

from apps.ai import orchestrator as orch_mod
from apps.ai.models import AgentConfig, AgentRun, Conversation, Execution, ExecutionStatus, Message, Mode, ProviderCredential
from apps.ai.orchestrator import Orchestrator
from apps.ai.providers import ProviderUnavailable
from apps.ai.providers.base import ChatResult
from apps.ai.services import ensure_agent_configs, get_ai_settings, set_api_key
from apps.crm.models import Contact


def new_execution(company, user, mode=Mode.QUICK, question="Como aumentar as vendas com marketing?", agent=""):
    conv = Conversation.objects.create(company=company, user=user, title="t")
    ex = Execution.objects.create(company=company, conversation=conv, user=user, mode=mode, question=question, specialist_agent=agent)
    Message.objects.create(company=company, conversation=conv, role="user", content=question, execution=ex)
    return ex


def run(ex):
    Orchestrator(ex).run()
    ex.refresh_from_db()
    return ex


def test_quick_mode_with_mock(company, admin):
    ex = run(new_execution(company, admin))
    assert ex.status == ExecutionStatus.COMPLETED
    answer = ex.messages.get(role="assistant").content
    assert "[SIMULADO]" in answer
    (r,) = ex.runs.all()
    assert r.agent == "master" and r.provider == "mock" and ex.total_input_tokens > 0


def test_collaborative_flow_has_plan_work_review_final(company, admin, settings):
    settings.AI_LLM_PLAN_MODES = {"collaborative", "deep"}
    ex = run(new_execution(company, admin, Mode.COLLABORATIVE))
    assert ex.status == ExecutionStatus.COMPLETED
    phases = [r.phase for r in ex.runs.order_by("step", "id")]
    assert phases[0] == "plan" and phases[-1] == "final" and "work" in phases and "review" in phases
    assert ex.plan_source == "llm"
    assert ex.runs.filter(phase="work").count() >= 2
    assert ex.total_input_tokens == sum(r.input_tokens for r in ex.runs.all())


def test_collaborative_passes_dependencies(company, admin):
    ex = run(new_execution(company, admin, Mode.COLLABORATIVE, "campanha de marketing para vender mais"))
    creative = ex.runs.get(agent="creative", phase="work")
    assert "strategist" in creative.inputs_from
    assert creative.step > ex.runs.get(agent="strategist", phase="work").step


def test_deep_mode_adds_draft_and_second_review(company, admin):
    ex = run(new_execution(company, admin, Mode.DEEP))
    assert ex.status == ExecutionStatus.COMPLETED
    assert ex.runs.filter(phase="draft").count() == 1
    assert ex.runs.filter(phase="review", agent="reviewer").count() == 2


def test_specialist_mode(company, admin):
    ex = run(new_execution(company, admin, Mode.SPECIALIST, "dúvida de segurança", "security"))
    assert ex.status == ExecutionStatus.COMPLETED
    assert ex.runs.get().agent == "security"


def test_disabled_specialist_fails(company, admin):
    ensure_agent_configs(company)
    AgentConfig.objects.filter(company=company, code="security").update(is_enabled=False)
    ex = run(new_execution(company, admin, Mode.SPECIALIST, "x", "security"))
    assert ex.status == ExecutionStatus.FAILED


def test_fallback_between_providers(company, admin, monkeypatch):
    primary = ProviderCredential(company=company, provider="openai", priority=1)
    set_api_key(primary, "sk-primary-1234")
    primary.save()
    secondary = ProviderCredential(company=company, provider="groq", priority=2)
    set_api_key(secondary, "gsk-secondary-1234")
    secondary.save()
    from apps.ai.providers import REAL_PROVIDERS

    def fail(*a, **k):
        raise ProviderUnavailable("fora do ar")

    monkeypatch.setattr(REAL_PROVIDERS["openai"], "chat", fail)
    monkeypatch.setattr(REAL_PROVIDERS["groq"], "chat", lambda **k: ChatResult("resposta groq", 10, 5, k["model"]))
    ex = run(new_execution(company, admin))
    assert ex.status == ExecutionStatus.COMPLETED
    r = ex.runs.get()
    assert r.provider == "groq" and r.fallback_from == ["openai"]
    primary.refresh_from_db()
    assert primary.last_status == "error" and "sk-primary" not in primary.last_error
    assert ex.messages.get(role="assistant").content == "resposta groq"


def test_mock_never_masks_real_provider_failure(company, admin, monkeypatch):
    cred = ProviderCredential(company=company, provider="openai")
    set_api_key(cred, "sk-primary-1234")
    cred.save()
    from apps.ai.providers import REAL_PROVIDERS

    monkeypatch.setattr(REAL_PROVIDERS["openai"], "chat", lambda **k: (_ for _ in ()).throw(ProviderUnavailable("x")))
    ex = run(new_execution(company, admin))
    assert ex.status == ExecutionStatus.FAILED
    assert not ex.messages.filter(role="assistant").exists()


def test_no_provider_without_mock_fails_clearly(company, admin, settings):
    settings.AI_ALLOW_MOCK = False
    ex = run(new_execution(company, admin))
    assert ex.status == ExecutionStatus.FAILED and "provedor" in ex.error.lower()


def test_agent_failure_is_reported_in_final(company, admin):
    ensure_agent_configs(company)
    AgentConfig.objects.filter(company=company, code="strategist").update(provider="mock", model="wtx-mock-fail")
    ex = run(new_execution(company, admin, Mode.COLLABORATIVE, "vendas e marketing e dados de receita"))
    assert ex.status == ExecutionStatus.COMPLETED
    assert ex.runs.filter(agent="strategist", status="failed").exists()
    final = ex.runs.get(phase="final")
    assert "não conseguiram responder" in final.task


def test_call_limit_stops_with_partial_result(company, admin, settings):
    settings.AI_MAX_CALLS_PER_EXECUTION = 4
    ex = run(new_execution(company, admin, Mode.DEEP, "vendas marketing dados segurança"))
    assert ex.runs.count() <= 4
    assert ex.status in (ExecutionStatus.COMPLETED, ExecutionStatus.FAILED)


def test_token_cap_per_execution(company, admin, settings):
    settings.AI_LLM_PLAN_MODES = {"collaborative", "deep"}
    settings.AI_MAX_TOKENS_PER_EXECUTION = 1
    ex = run(new_execution(company, admin, Mode.COLLABORATIVE))
    # A primeira chamada (plano) excede o teto; trabalho não continua, mas a execução termina de forma definida.
    assert ex.runs.filter(phase="work").count() == 0
    assert ex.status in (ExecutionStatus.COMPLETED, ExecutionStatus.FAILED)


def test_monthly_plan_limit_blocks(company, admin):
    sub = company.subscription
    sub.plan.ai_monthly_token_limit = 100
    sub.plan.save()
    ex = new_execution(company, admin)
    AgentRun.objects.create(company=company, execution=ex, agent="master", phase="quick", input_tokens=100, output_tokens=50, status="completed")
    ex2 = run(new_execution(company, admin))
    assert ex2.status == ExecutionStatus.FAILED and "franquia" in ex2.error


def test_monthly_cost_limit_blocks(company, admin):
    from decimal import Decimal

    s = get_ai_settings(company)
    s.monthly_cost_limit_usd = Decimal("1.00")
    s.save()
    ex = new_execution(company, admin)
    AgentRun.objects.create(company=company, execution=ex, agent="master", phase="quick", cost_usd=Decimal("1.50"), status="completed")
    ex2 = run(new_execution(company, admin))
    assert ex2.status == ExecutionStatus.FAILED and "custo" in ex2.error


def test_cancel_before_start(company, admin):
    ex = new_execution(company, admin)
    Execution.objects.filter(pk=ex.pk).update(cancel_requested=True)
    ex = run(ex)
    assert ex.status == ExecutionStatus.CANCELED and ex.runs.count() == 0


def test_cancel_between_waves(company, admin, monkeypatch, settings):
    settings.AI_LLM_PLAN_MODES = {"collaborative", "deep"}
    ex = new_execution(company, admin, Mode.COLLABORATIVE)
    original = orch_mod.run_call

    def cancel_after_plan(call):
        out = original(call)
        if call.phase == "plan":
            Execution.objects.filter(pk=ex.pk).update(cancel_requested=True)
        return out

    monkeypatch.setattr(orch_mod, "run_call", cancel_after_plan)
    ex = run(ex)
    assert ex.status == ExecutionStatus.CANCELED
    assert not ex.runs.filter(phase="final").exists()


def test_business_data_only_when_authorized_and_aggregated(company, admin, monkeypatch):
    Contact.objects.create(company=company, name="Fulano Secreto", email="fulano@segredo.test", phone="61999990000", notes="nota privada")
    seen = []
    original = orch_mod.run_call
    monkeypatch.setattr(orch_mod, "run_call", lambda call: (seen.append(call), original(call))[1])

    run(new_execution(company, admin))
    assert not any("Indicadores agregados" in c.system for c in seen)

    s = get_ai_settings(company)
    s.share_business_data = True
    s.save()
    seen.clear()
    run(new_execution(company, admin))
    blob = " ".join(c.system + c.user for c in seen)
    assert "Contatos no total: 1" in blob
    for secret in ("Fulano", "segredo.test", "61999990000", "nota privada"):
        assert secret not in blob


def test_history_excludes_current_execution(company, admin):
    ex1 = run(new_execution(company, admin, question="primeira pergunta"))
    Message.objects.create(company=company, conversation=ex1.conversation, role="user", content="segunda pergunta")
    ex2 = Execution.objects.create(company=company, conversation=ex1.conversation, user=admin, mode=Mode.QUICK, question="terceira")
    Message.objects.create(company=company, conversation=ex1.conversation, role="user", content="terceira", execution=ex2)
    history = Orchestrator(ex2)._history
    assert "primeira pergunta" in history and "segunda pergunta" in history and "terceira" not in history


def test_api_keys_not_leaked_into_runs(company, admin, monkeypatch):
    cred = ProviderCredential(company=company, provider="groq")
    set_api_key(cred, "gsk-TOPSECRETKEY99")
    cred.save()
    from apps.ai.providers import REAL_PROVIDERS

    monkeypatch.setattr(REAL_PROVIDERS["groq"], "chat", lambda **k: ChatResult("ok", 1, 1, k["model"]))
    ex = run(new_execution(company, admin))
    for r in ex.runs.all():
        assert "TOPSECRET" not in (r.task + r.output + r.error)
    assert "TOPSECRET" not in cred.api_key_encrypted


def test_collaborative_default_skips_llm_plan_call(company, admin):
    ex = run(new_execution(company, admin, Mode.COLLABORATIVE, "campanha de marketing para vender mais"))
    assert ex.status == ExecutionStatus.COMPLETED
    assert ex.runs.filter(phase="plan").count() == 0
    assert ex.plan_source == "heuristic"
    assert ex.runs.filter(phase="work").count() >= 1 and ex.runs.filter(phase="final").count() == 1


def test_deep_still_uses_llm_plan(company, admin):
    ex = run(new_execution(company, admin, Mode.DEEP))
    assert ex.runs.filter(phase="plan").count() == 1
    assert ex.plan_source == "llm"
