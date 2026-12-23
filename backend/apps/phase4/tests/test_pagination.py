import pytest
from django.utils import timezone

from apps.core.testing import client_for, make_company, make_user
from apps.phase4.models import AutomationRun, AutomationRule, Conversation, KnowledgeDocument, Message

pytestmark = pytest.mark.django_db
BASE = "/api/phase4"


@pytest.fixture
def ctx():
    company = make_company("Pag", plan="enterprise")
    return company, client_for(make_user(company, "p@x.test"))


def test_lista_de_documentos_segue_sendo_uma_lista_mas_limitada(ctx):
    company, c = ctx
    KnowledgeDocument.objects.bulk_create([KnowledgeDocument(company=company, title=f"D{i}", content="x") for i in range(230)])
    r = c.get(f"{BASE}/knowledge/documents/")
    assert r.status_code == 200 and isinstance(r.json(), list)  # contrato antigo preservado
    assert len(r.json()) == 200
    assert r["X-Total-Count"] == "230" and r["X-Truncated"] == "true"
    assert r.json()[0]["title"] == "D229"  # os mais novos primeiro


def test_limit_e_teto(ctx):
    company, c = ctx
    KnowledgeDocument.objects.bulk_create([KnowledgeDocument(company=company, title=f"D{i}", content="x") for i in range(30)])
    assert len(c.get(f"{BASE}/knowledge/documents/?limit=10").json()) == 10
    assert len(c.get(f"{BASE}/knowledge/documents/?limit=abc").json()) == 30
    assert len(c.get(f"{BASE}/knowledge/documents/?limit=999999").json()) == 30  # teto 500, só há 30
    assert c.get(f"{BASE}/knowledge/documents/?limit=0").status_code == 200


def test_lista_pequena_nao_e_marcada_como_truncada(ctx):
    company, c = ctx
    KnowledgeDocument.objects.create(company=company, title="Um", content="x")
    r = c.get(f"{BASE}/knowledge/documents/")
    assert r["X-Truncated"] == "false" and r["X-Total-Count"] == "1"


def test_com_page_a_paginacao_e_de_verdade(ctx):
    company, c = ctx
    KnowledgeDocument.objects.bulk_create([KnowledgeDocument(company=company, title=f"D{i}", content="x") for i in range(60)])
    r = c.get(f"{BASE}/knowledge/documents/?page=3")
    body = r.json()
    assert body["count"] == 60 and len(body["results"]) == 10 and body["next"] is None and body["previous"]
    assert c.get(f"{BASE}/knowledge/documents/?page=9").status_code == 404


def test_conversas_vem_da_mais_recente_para_a_mais_antiga_e_sem_data_por_ultimo(ctx):
    company, c = ctx
    now = timezone.now()
    old = Conversation.objects.create(company=company, wa_id="velha", last_message_at=now - timezone.timedelta(days=3))
    new = Conversation.objects.create(company=company, wa_id="nova", last_message_at=now)
    none = Conversation.objects.create(company=company, wa_id="sem-data")
    assert [x["wa_id"] for x in c.get(f"{BASE}/conversations/").json()] == ["nova", "velha", "sem-data"]


def test_mensagens_da_conversa_ficam_as_ultimas_em_ordem_cronologica(ctx):
    company, c = ctx
    conv = Conversation.objects.create(company=company, wa_id="1")
    Message.objects.bulk_create([Message(company=company, conversation=conv, direction="inbound", body=f"m{i}") for i in range(250)])
    r = c.get(f"{BASE}/messages/?conversation={conv.id}")
    bodies = [m["body"] for m in r.json()]
    assert len(bodies) == 200 and bodies[0] == "m50" and bodies[-1] == "m249"
    assert r["X-Truncated"] == "true"


def test_limites_nao_vazam_entre_empresas(ctx):
    company, c = ctx
    other = make_company("Outra", plan="enterprise")
    KnowledgeDocument.objects.create(company=other, title="alheio", content="x")
    assert c.get(f"{BASE}/knowledge/documents/").json() == []
    assert c.get(f"{BASE}/knowledge/documents/").headers["X-Total-Count"] == "0"
