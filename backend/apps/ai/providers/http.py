import re

import httpx
from django.conf import settings

from .base import ProviderAuthError, ProviderError, ProviderUnavailable

# Alguns provedores devolvem trechos da chave na mensagem de erro; nunca repassamos isso.
_KEYLIKE = re.compile(r"\b(?:sk|gsk|AIza|xai)[A-Za-z0-9_\-\*\.]{6,}")


def redact(text: str) -> str:
    return _KEYLIKE.sub("[chave]", text)[:200]


def _message(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return ""
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        return str(error.get("message", ""))
    if isinstance(error, str):
        return error
    return ""


def post_json(url: str, *, headers: dict, body: dict) -> dict:
    try:
        response = httpx.post(url, headers=headers, json=body, timeout=settings.AI_REQUEST_TIMEOUT)
    except httpx.TimeoutException:
        raise ProviderUnavailable("Tempo esgotado ao consultar o provedor.")
    except httpx.HTTPError:
        raise ProviderUnavailable("Falha de rede ao consultar o provedor.")

    status = response.status_code
    if status in (401, 403):
        raise ProviderAuthError("Chave de API inválida, expirada ou sem permissão.")
    if status == 404:
        raise ProviderError("Modelo ou endpoint não encontrado. Confira o nome do modelo.")
    if status == 429:
        raise ProviderUnavailable("Limite de requisições ou cota do provedor atingido.")
    if status >= 500:
        raise ProviderUnavailable(f"O provedor está indisponível (erro {status}).")
    if status >= 400:
        detail = redact(_message(response))
        raise ProviderError(f"Requisição recusada pelo provedor ({status}). {detail}".strip())
    try:
        return response.json()
    except ValueError:
        raise ProviderError("Resposta inválida do provedor.")
