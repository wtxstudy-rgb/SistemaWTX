import pytest

from apps.accounts.models import Role
from apps.ai.models import AgentRun, Execution, ProviderCredential
from apps.billing.models import Plan
from apps.core.testing import make_company

from .conftest import make_api


def send(api, content="Como aumentar as vendas?", **extra):
    return api.post("/api/ai/chat/", {"content": content, **extra}, format="json")


def test_requires_authentication(db):
    from rest_framework.test import APIClient

    assert APIClient().post("/api/ai/chat/", {"content": "x"}, format="json").status_code == 401


def test_send_and_read_answer(api):
    r = send(api)
    assert r.status_code == 201
    ex = api.get(f"/api/ai/executions/{r.data['execution']['id']}/").data
    assert ex["status"] == "completed" and "[SIMULADO]" in ex["answer"]["content"] and ex["runs"]
    conv = api.get(f"/api/ai/conversations/{r.data['conversation']['id']}/").data
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]


def test_follow_up_in_same_conversation(api):
    first = send(api).data
    r = send(api, "e depois?", conversation=first["conversation"]["id"])
    assert r.status_code == 201 and r.data["conversation"]["id"] == first["conversation"]["id"]


def test_validation(api):
    assert send(api, "").status_code == 400
    assert send(api, "x" * 9000).status_code == 400
    assert send(api, mode="specialist").status_code == 400
    assert send(api, attachments=[{"name": "a.exe", "text": "x"}]).status_code == 400
    assert send(api, attachments=[{"name": f"{i}.txt", "text": "x"} for i in range(4)]).status_code == 400
    assert send(api, mode="nope").status_code == 400


def test_attachment_reaches_execution(api):
    r = send(api, attachments=[{"name": "dados.csv", "text": "a,b\n1,2"}])
    ex = Execution.objects.get(pk=r.data["execution"]["id"])
    assert "a,b" in ex.attachments_text
    assert r.data["message"]["attachments"][0]["name"] == "dados.csv"


def test_conversations_are_private_even_from_admin(company, api):
    cid = send(api).data["conversation"]["id"]
    other = make_api(company, "staff@acme.test", Role.STAFF)
    assert other.get("/api/ai/conversations/").data["results"] == []
    assert other.get(f"/api/ai/conversations/{cid}/").status_code == 404
    assert other.post("/api/ai/chat/", {"content": "x", "conversation": cid}, format="json").status_code == 404


def test_cross_tenant_isolation(api):
    r = send(api).data
    foreign = make_company("Outra", plan="enterprise")
    stranger = make_api(foreign, "x@outra.test", Role.ADMIN)
    assert stranger.get(f"/api/ai/conversations/{r['conversation']['id']}/").status_code == 404
    assert stranger.get(f"/api/ai/executions/{r['execution']['id']}/").status_code == 404
    assert stranger.post(f"/api/ai/executions/{r['execution']['id']}/cancel/").status_code == 404
    assert stranger.get("/api/ai/activity/").data["results"] == []
    assert stranger.get("/api/ai/usage/").data["month"]["tokens"] == 0


def test_manager_sees_metrics_but_not_content(company, api):
    ex_id = send(api).data["execution"]["id"]
    manager = make_api(company, "m@acme.test", Role.MANAGER)
    ex = manager.get(f"/api/ai/executions/{ex_id}/").data
    assert ex["answer"] is None and ex["question"] is None
    assert all(run["output"] is None and run["task"] is None for run in ex["runs"])
    assert ex["total_input_tokens"] > 0
    item = manager.get("/api/ai/activity/").data["results"][0]
    assert item["question"] is None
    assert api.get("/api/ai/activity/").data["results"][0]["question"]


def test_staff_cannot_see_others_executions_or_company_data(company, api):
    ex_id = send(api).data["execution"]["id"]
    staff = make_api(company, "s@acme.test", Role.STAFF)
    assert staff.get(f"/api/ai/executions/{ex_id}/").status_code == 404
    assert staff.get("/api/ai/usage/").status_code == 403
    assert staff.get("/api/ai/activity/").status_code == 403
    assert staff.get("/api/ai/providers/").status_code == 403


def test_viewer_cannot_use_ai(company):
    assert send(make_api(company, "v@acme.test", Role.VIEWER)).status_code == 403


def test_plan_gating(db):
    starter = make_company("Peq", plan="starter")
    pro = make_company("Med", plan="professional")
    api_s = make_api(starter, "a@peq.test", Role.ADMIN)
    api_p = make_api(pro, "a@med.test", Role.ADMIN)
    assert send(api_s).status_code == 201  # Starter tem franquia de IA
    assert send(api_p, mode="collaborative").status_code == 403  # multiagente é Enterprise
    assert send(api_p, mode="deep").status_code == 403
    Plan.objects.filter(code="starter").update(ai_monthly_token_limit=0)
    api_s = make_api(type(starter).objects.get(pk=starter.pk), "b@peq.test", Role.ADMIN)  # empresa recarregada: sem plano em cache
    assert send(api_s).status_code == 403


def test_suspended_or_unsubscribed_company_blocked(db):
    c = make_company("Sem", subscribed=False)
    assert send(make_api(c, "a@sem.test", Role.ADMIN)).status_code == 403


def test_monthly_limit_returns_429(company, api, admin):
    company.subscription.plan.ai_monthly_token_limit = 10
    company.subscription.plan.save()
    first = send(api)
    assert first.status_code in (201, 429)
    AgentRun.objects.create(company=company, execution=Execution.objects.first(), agent="master", phase="quick", input_tokens=50, status="completed")
    assert send(api).status_code == 429


def test_cancel_endpoint_and_permissions(company, api, settings):
    settings.AI_RUN_INLINE = False
    settings.CELERY_TASK_ALWAYS_EAGER = False
    settings.AI_EXECUTION_BACKEND = "celery"
    from apps.ai import tasks

    tasks.run_execution.delay = lambda *a, **k: None  # fila simulada: execução fica "queued"
    r = send(api)
    ex_id = r.data["execution"]["id"]
    assert r.data["execution"]["status"] == "queued"
    assert send(api, conversation=r.data["conversation"]["id"]).status_code == 409  # uma execução por vez
    staff = make_api(company, "s@acme.test", Role.STAFF)
    assert staff.post(f"/api/ai/executions/{ex_id}/cancel/").status_code == 404
    assert api.post(f"/api/ai/executions/{ex_id}/cancel/").status_code == 200
    assert api.get(f"/api/ai/executions/{ex_id}/").data["status"] == "canceled"
    assert api.post(f"/api/ai/executions/{ex_id}/cancel/").status_code == 409


def test_broker_down_marks_failed(api, settings):
    settings.AI_RUN_INLINE = False
    settings.CELERY_TASK_ALWAYS_EAGER = False
    settings.AI_EXECUTION_BACKEND = "celery"
    from apps.ai import tasks

    def boom(*a, **k):
        raise ConnectionError("redis")

    tasks.run_execution.delay = boom
    r = send(api)
    assert api.get(f"/api/ai/executions/{r.data['execution']['id']}/").data["status"] == "failed"


def test_delete_conversation_and_export(api):
    cid = send(api).data["conversation"]["id"]
    export = api.get(f"/api/ai/conversations/{cid}/export/")
    assert export.status_code == 200 and "text/markdown" in export["Content-Type"]
    assert "[SIMULADO]" in export.content.decode()
    assert api.delete(f"/api/ai/conversations/{cid}/").status_code == 204
    assert api.get(f"/api/ai/conversations/{cid}/").status_code == 404


# ---------- Control Center ----------

def test_provider_key_encrypted_and_never_returned(api, company):
    r = api.put("/api/ai/providers/openai/", {"api_key": "sk-SUPERSECRET1234", "is_enabled": True}, format="json")
    assert r.status_code == 200 and r.data["configured"] and r.data["key_hint"] == "1234"
    assert "SUPERSECRET" not in str(r.data)
    cred = ProviderCredential.objects.get(company=company, provider="openai")
    assert "SUPERSECRET" not in cred.api_key_encrypted
    listing = api.get("/api/ai/providers/")
    assert "SUPERSECRET" not in listing.content.decode()
    from apps.core.models import AuditLog

    assert not any("SUPERSECRET" in str(a.metadata) for a in AuditLog.objects.all())


def test_provider_update_without_key_keeps_key(api, company):
    api.put("/api/ai/providers/openai/", {"api_key": "sk-SUPERSECRET1234"}, format="json")
    r = api.put("/api/ai/providers/openai/", {"is_enabled": False, "priority": 3}, format="json")
    assert r.status_code == 200 and r.data["key_hint"] == "1234" and not r.data["is_enabled"]


def test_provider_requires_key_first_time_and_valid_code(api):
    assert api.put("/api/ai/providers/openai/", {"is_enabled": True}, format="json").status_code == 400
    assert api.put("/api/ai/providers/skynet/", {"api_key": "sk-abcdefgh"}, format="json").status_code == 404
    assert api.put("/api/ai/providers/mock/", {"api_key": "sk-abcdefgh"}, format="json").status_code == 404
    assert api.put("/api/ai/providers/openai/", {"api_key": "curta"}, format="json").status_code == 400


def test_provider_admin_only(company):
    manager = make_api(company, "m@acme.test", Role.MANAGER)
    assert manager.put("/api/ai/providers/openai/", {"api_key": "sk-abcdefgh"}, format="json").status_code == 403
    assert manager.get("/api/ai/providers/").status_code == 200
    assert manager.post("/api/ai/providers/openai/test/").status_code == 403


def test_provider_isolation_between_companies(api):
    api.put("/api/ai/providers/openai/", {"api_key": "sk-abcdefgh1"}, format="json")
    other = make_api(make_company("Z", plan="enterprise"), "z@z.test", Role.ADMIN)
    row = next(p for p in other.get("/api/ai/providers/").data if p["code"] == "openai")
    assert not row["configured"]


def test_provider_test_endpoint(api, monkeypatch):
    from apps.ai.providers import REAL_PROVIDERS, ProviderAuthError
    from apps.ai.providers.base import ChatResult

    assert api.post("/api/ai/providers/openai/test/").status_code == 400  # sem chave
    api.put("/api/ai/providers/openai/", {"api_key": "sk-abcdefgh1"}, format="json")
    monkeypatch.setattr(REAL_PROVIDERS["openai"], "chat", lambda **k: ChatResult("ok", 1, 1, k["model"]))
    assert api.post("/api/ai/providers/openai/test/").data["ok"] is True
    from django.core.cache import cache

    cache.clear()

    def bad(**k):
        raise ProviderAuthError("Chave de API inválida, expirada ou sem permissão.")

    monkeypatch.setattr(REAL_PROVIDERS["openai"], "chat", bad)
    r = api.post("/api/ai/providers/openai/test/").data
    assert r["ok"] is False and "inválida" in r["error"]
    row = next(p for p in api.get("/api/ai/providers/").data if p["code"] == "openai")
    assert row["last_status"] == "error"


def test_provider_test_is_throttled(api, monkeypatch):
    from apps.ai.providers import REAL_PROVIDERS
    from apps.ai.providers.base import ChatResult

    api.put("/api/ai/providers/openai/", {"api_key": "sk-abcdefgh1"}, format="json")
    monkeypatch.setattr(REAL_PROVIDERS["openai"], "chat", lambda **k: ChatResult("ok", 1, 1, k["model"]))
    codes = [api.post("/api/ai/providers/openai/test/").status_code for _ in range(8)]
    assert 429 in codes


def test_delete_provider(api):
    api.put("/api/ai/providers/openai/", {"api_key": "sk-abcdefgh1"}, format="json")
    assert api.delete("/api/ai/providers/openai/").status_code == 204
    assert api.delete("/api/ai/providers/openai/").status_code == 404


def test_agents_list_and_update(company, api):
    agents = api.get("/api/ai/agents/").data
    assert [a["code"] for a in agents][:2] == ["master", "analyst"] and len(agents) == 8
    r = api.patch("/api/ai/agents/security/", {"is_enabled": False, "can_collaborate": False, "model": "gpt-4o"}, format="json")
    assert r.status_code == 200 and r.data["is_enabled"] is False
    assert api.patch("/api/ai/agents/security/", {"model": "x y; drop"}, format="json").status_code == 400
    assert api.patch("/api/ai/agents/ghost/", {"is_enabled": False}, format="json").status_code == 404
    assert send(api, mode="specialist", agent="security").status_code == 400
    staff = make_api(company, "s@acme.test", Role.STAFF)
    assert staff.patch("/api/ai/agents/master/", {"is_enabled": False}, format="json").status_code == 403
    assert "model" not in staff.get("/api/ai/agents/").data[0]


def test_disabled_agent_excluded_from_collaboration(api):
    api.patch("/api/ai/agents/security/", {"can_collaborate": False}, format="json")
    r = send(api, "segurança, risco, vazamento e lgpd", mode="collaborative")
    ex = api.get(f"/api/ai/executions/{r.data['execution']['id']}/").data
    assert all(run["agent"] != "security" for run in ex["runs"])


def test_ai_settings(company, api):
    assert api.get("/api/ai/settings/").data["share_business_data"] is False
    r = api.patch("/api/ai/settings/", {"share_business_data": True, "monthly_cost_limit_usd": "5.00", "max_agents_per_run": 3}, format="json")
    assert r.status_code == 200 and r.data["share_business_data"] is True
    assert api.patch("/api/ai/settings/", {"max_agents_per_run": 20}, format="json").status_code == 400
    manager = make_api(company, "m@acme.test", Role.MANAGER)
    assert manager.patch("/api/ai/settings/", {"share_business_data": False}, format="json").status_code == 403
    assert manager.get("/api/ai/settings/").status_code == 200


def test_usage_numbers_match_runs(api):
    send(api, mode="collaborative")
    ex = Execution.objects.get()
    u = api.get("/api/ai/usage/").data
    runs = list(ex.runs.all())
    assert u["month"]["tokens"] == sum(r.input_tokens + r.output_tokens for r in runs)
    assert u["month"]["calls"] == len(runs) and u["cost_is_estimate"] is True
    assert sum(d["tokens"] for d in u["daily"]) == u["month"]["tokens"]
    assert u["executions"]["completed"] == 1
    assert api.get("/api/ai/usage/?days=0").status_code == 400
    assert api.get("/api/ai/usage/?days=abc").status_code == 400


def test_status_reports_simulated_mode_for_any_member(company, api, settings):
    settings.AI_ALLOW_MOCK = True
    staff = make_api(company, "viewer@acme.test", Role.VIEWER)
    assert staff.get("/api/ai/status/").data == {"ready": True, "providers": 0, "simulated": True, "platform": False}


def test_status_not_ready_without_provider_and_without_mock(api, settings):
    settings.AI_ALLOW_MOCK = False
    assert api.get("/api/ai/status/").data == {"ready": False, "providers": 0, "simulated": False, "platform": False}
