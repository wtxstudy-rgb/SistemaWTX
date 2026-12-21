import pytest

from apps.ai.models import AgentConfig
from apps.ai.services import ensure_agent_configs
from apps.core.testing import client_for, make_company, make_user

pytestmark = pytest.mark.django_db


def _setup(plan="starter"):
    company = make_company("Limites", plan=plan)
    user = make_user(company, "adm@limites.test")
    ensure_agent_configs(company)
    return company, client_for(user)


def _patch(client, code, enabled):
    return client.patch(f"/api/ai/agents/{code}/", {"is_enabled": enabled}, format="json")


def test_starter_nao_liga_segundo_agente():
    company, client = _setup("starter")
    AgentConfig.objects.for_company(company).update(is_enabled=False)
    assert _patch(client, "master", True).status_code == 200
    r = _patch(client, "analyst", True)
    assert r.status_code == 403 and "agente" in r.json()["detail"]
    assert AgentConfig.objects.for_company(company).filter(is_enabled=True).count() == 1


def test_trocar_de_agente_desligando_um_antes_funciona():
    company, client = _setup("starter")
    AgentConfig.objects.for_company(company).update(is_enabled=False)
    assert _patch(client, "master", True).status_code == 200
    assert _patch(client, "master", False).status_code == 200
    assert _patch(client, "analyst", True).status_code == 200


def test_agentes_ja_ligados_acima_do_limite_continuam_e_edicao_nao_e_barrada():
    company, client = _setup("starter")  # todos os agentes nascem ligados (acima do limite de 1)
    total = AgentConfig.objects.for_company(company).filter(is_enabled=True).count()
    assert total > 1
    r = client.patch("/api/ai/agents/master/", {"extra_instructions": "Seja breve."}, format="json")
    assert r.status_code == 200
    assert _patch(client, "master", True).status_code == 200  # já estava ligado: não é "ligar de novo"
    assert AgentConfig.objects.for_company(company).filter(is_enabled=True).count() == total


def test_plano_maior_tem_limite_maior():
    company, client = _setup("professional")  # max_agents = 5
    AgentConfig.objects.for_company(company).update(is_enabled=False)
    codes = ["master", "analyst", "developer", "strategist", "creative"]
    assert all(_patch(client, c, True).status_code == 200 for c in codes)
    assert _patch(client, "researcher", True).status_code == 403


def test_limite_e_por_empresa():
    a, client_a = _setup("starter")
    b = make_company("Outra", plan="starter")
    ensure_agent_configs(b)
    AgentConfig.objects.for_company(a).update(is_enabled=False)
    assert _patch(client_a, "master", True).status_code == 200
    assert AgentConfig.objects.for_company(b).filter(is_enabled=True).count() == len(AgentConfig.objects.for_company(b))
