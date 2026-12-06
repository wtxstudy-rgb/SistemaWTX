"""Embeddings do Gemini para a busca semântica da base de conhecimento."""
import math

import httpx
from django.conf import settings

BATCH = 50
BASE = "https://generativelanguage.googleapis.com/v1beta"


class EmbeddingsDisabled(RuntimeError):
    pass


class EmbeddingError(RuntimeError):
    """Mensagem segura (sem chave)."""


def enabled():
    return bool(settings.EMBEDDINGS_ENABLED and settings.EMBEDDINGS_API_KEY)


def model_id():
    return f"{settings.EMBEDDINGS_MODEL}:{settings.EMBEDDINGS_DIMENSIONS}"


def _normalize(vec):
    # Vetores truncados (outputDimensionality < padrão) precisam ser normalizados para o cosseno valer.
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [round(x / norm, 6) for x in vec]


def _post(path, body):
    if not enabled():
        raise EmbeddingsDisabled("Embeddings desativados.")
    try:
        r = httpx.post(f"{BASE}/{path}", json=body, timeout=30, headers={"x-goog-api-key": settings.EMBEDDINGS_API_KEY})
    except httpx.HTTPError:
        raise EmbeddingError("Falha de rede ao gerar embeddings.")
    if r.status_code >= 400:
        raise EmbeddingError(f"O provedor de embeddings recusou a requisição ({r.status_code}).")
    try:
        return r.json()
    except ValueError:
        raise EmbeddingError("Resposta inválida do provedor de embeddings.")


def embed_documents(texts):
    out = []
    model = f"models/{settings.EMBEDDINGS_MODEL}"
    for i in range(0, len(texts), BATCH):
        reqs = [{"model": model, "content": {"parts": [{"text": t}]}, "taskType": "RETRIEVAL_DOCUMENT",
                 "outputDimensionality": settings.EMBEDDINGS_DIMENSIONS} for t in texts[i:i + BATCH]]
        data = _post(f"{model}:batchEmbedContents", {"requests": reqs})
        vecs = [e.get("values") for e in data.get("embeddings", [])]
        if len(vecs) != len(reqs) or not all(isinstance(v, list) and v for v in vecs):
            raise EmbeddingError("Resposta de embeddings incompleta.")
        out += [_normalize(v) for v in vecs]
    return out


def embed_query(text):
    model = f"models/{settings.EMBEDDINGS_MODEL}"
    data = _post(f"{model}:embedContent", {"model": model, "content": {"parts": [{"text": text[:2000]}]},
                                           "taskType": "RETRIEVAL_QUERY", "outputDimensionality": settings.EMBEDDINGS_DIMENSIONS})
    vec = (data.get("embedding") or {}).get("values")
    if not isinstance(vec, list) or not vec:
        raise EmbeddingError("Resposta de embeddings inválida.")
    return _normalize(vec)


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b)) if len(a) == len(b) else 0.0
