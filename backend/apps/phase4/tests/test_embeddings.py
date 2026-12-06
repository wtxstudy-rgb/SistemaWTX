from unittest import mock

import httpx
import pytest

from apps.core.testing import client_for, make_company, make_user
from apps.phase4 import embeddings
from apps.phase4.models import KnowledgeChunk, KnowledgeDocument
from apps.phase4.services import index_document, retrieve

# Espaço de 3 dimensões: eixo 0 = "preço", eixo 1 = "horário", eixo 2 = "outros".
AXES = {"preço": [1, 0, 0], "valor": [0.9, 0.1, 0], "horário": [0, 1, 0], "expediente": [0.05, 0.95, 0], "gato": [0, 0, 1]}


def vec_for(text):
    for word, v in AXES.items():
        if word in text.lower():
            return v
    return [0.3, 0.3, 0.3]


def fake_post(url, json=None, headers=None, timeout=None):
    if "batchEmbedContents" in url:
        return httpx.Response(200, json={"embeddings": [{"values": vec_for(r["content"]["parts"][0]["text"])} for r in json["requests"]]}, request=httpx.Request("POST", url))
    return httpx.Response(200, json={"embedding": {"values": vec_for(json["content"]["parts"][0]["text"])}}, request=httpx.Request("POST", url))


@pytest.fixture
def on(settings):
    settings.EMBEDDINGS_ENABLED, settings.EMBEDDINGS_API_KEY = True, "k-secreta"
    settings.EMBEDDINGS_DIMENSIONS, settings.EMBEDDINGS_MIN_SCORE = 3, 0.5
    with mock.patch("apps.phase4.embeddings.httpx.post", side_effect=fake_post) as m:
        yield m


@pytest.fixture
def company(db):
    return make_company("Emp", plan="enterprise")


def doc(company, title, content):
    d = KnowledgeDocument.objects.create(company=company, title=title, content=content)
    index_document(d)
    return d


def test_disabled_by_default_keeps_lexical_only(company):
    d = doc(company, "A", "Nosso preço é acessível.")
    assert KnowledgeChunk.objects.get().embedding is None and "embedding_model" not in d.metadata
    assert retrieve(company, "preço")[0]["match"] == "lexical"


def test_semantic_finds_synonyms_without_shared_words(company, on):
    doc(company, "Preços", "Veja o preço dos planos.")
    doc(company, "Funcionamento", "Nosso horário de atendimento é das 9h às 18h.")
    doc(company, "Gatos", "Adotamos um gato.")
    r = retrieve(company, "qual o valor?")
    assert r[0]["citation"] == "Preços" and r[0]["match"] == "semantic" and r[0]["score"] > 0.9
    assert [x["citation"] for x in retrieve(company, "expediente")][0] == "Funcionamento"
    assert all(x["citation"] != "Gatos" for x in retrieve(company, "valor"))     # abaixo do limiar


def test_vectors_are_normalized_and_tenant_scoped(company, on):
    other = make_company("Outra", plan="enterprise")
    doc(other, "Segredo", "O preço secreto da outra empresa.")
    doc(company, "Meu", "Meu preço público.")
    chunk = KnowledgeChunk.objects.get(company=company)
    assert abs(sum(x * x for x in chunk.embedding) - 1) < 1e-3
    assert [x["citation"] for x in retrieve(company, "valor")] == ["Meu"]


def test_provider_failure_on_index_keeps_document_searchable(company, settings):
    settings.EMBEDDINGS_ENABLED, settings.EMBEDDINGS_API_KEY = True, "k-secreta"
    with mock.patch("apps.phase4.embeddings.httpx.post", return_value=httpx.Response(403, json={}, request=httpx.Request("POST", "x"))):
        d = doc(company, "A", "O preço está aqui.")
    d.refresh_from_db()
    assert d.status == "ready" and "recusou" in d.metadata["embedding_error"] and "k-secreta" not in d.metadata["embedding_error"]
    assert retrieve(company, "preço")[0]["match"] == "lexical"


def test_query_failure_falls_back_to_lexical(company, on, settings):
    doc(company, "A", "O preço está aqui.")
    with mock.patch("apps.phase4.embeddings.httpx.post", return_value=httpx.Response(500, json={}, request=httpx.Request("POST", "x"))):
        r = retrieve(company, "preço")
    assert r and r[0]["match"] == "lexical"


def test_old_chunks_without_vectors_still_found_and_stale_model_ignored(company, on, settings):
    d = doc(company, "A", "O preço está aqui.")
    d.metadata = {"embedding_model": "modelo-antigo:3"}; d.save()
    r = retrieve(company, "preço")
    assert r and r[0]["match"] == "lexical"          # vetor de outro modelo não é comparado


def test_reindex_endpoint_embeds_existing_documents(company, settings):
    d = doc(company, "A", "O preço está aqui.")
    assert KnowledgeChunk.objects.get().embedding is None
    settings.EMBEDDINGS_ENABLED, settings.EMBEDDINGS_API_KEY, settings.EMBEDDINGS_DIMENSIONS = True, "k", 3
    staff = make_user(company, "s@e.com", role="staff")
    with mock.patch("apps.phase4.embeddings.httpx.post", side_effect=fake_post):
        r = client_for(staff).post("/api/phase4/knowledge/documents/reindex/", {}, format="json")
    assert r.status_code == 200 and r.data["semantic"] is True
    assert KnowledgeChunk.objects.get().embedding == [1.0, 0.0, 0.0]
    assert client_for(make_user(company, "v@e.com", role="viewer")).post("/api/phase4/knowledge/documents/reindex/", {}, format="json").status_code == 403
