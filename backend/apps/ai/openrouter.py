"""Conectar com OpenRouter por login (OAuth com PKCE): o cliente autoriza no site do OpenRouter e o sistema recebe
uma chave própria dele, sem que ele copie nada. O uso é cobrado dos créditos do próprio cliente."""
import base64
import hashlib
import secrets

import httpx
from django.conf import settings
from django.core.cache import cache
from urllib.parse import urlencode

from .providers.base import ProviderError

STATE_TTL = 600  # o código de autorização do OpenRouter vale 10 minutos


def _cache_key(state: str) -> str:
    return f"openrouter-oauth:{state}"


def start(*, company_id: int, user_id: int, callback_url: str) -> str:
    """Guarda o verificador PKCE no servidor e devolve o endereço de autorização."""
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(24)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    cache.set(_cache_key(state), {"verifier": verifier, "company": company_id, "user": user_id}, STATE_TTL)
    query = urlencode({
        "callback_url": callback_url, "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
    })
    return f"{settings.OPENROUTER_AUTH_URL}?{query}"


def finish(*, company_id: int, user_id: int, code: str, state: str) -> str:
    """Valida o estado (uso único, mesma empresa e usuário) e troca o código pela chave. Devolve a chave."""
    key = _cache_key(state)
    saved = cache.get(key)
    cache.delete(key)  # uso único
    if not saved or saved["company"] != company_id or saved["user"] != user_id:
        raise ProviderError("O pedido de conexão expirou ou é inválido. Tente conectar de novo.")
    try:
        response = httpx.post(
            settings.OPENROUTER_KEYS_URL,
            json={"code": code, "code_verifier": saved["verifier"], "code_challenge_method": "S256"},
            timeout=settings.AI_REQUEST_TIMEOUT,
        )
    except httpx.HTTPError:
        raise ProviderError("Não foi possível falar com o OpenRouter. Tente novamente.")
    if response.status_code >= 400:
        raise ProviderError("O OpenRouter recusou a conexão. Tente conectar de novo.")
    try:
        api_key = str(response.json().get("key", ""))
    except ValueError:
        api_key = ""
    if len(api_key) < 8:
        raise ProviderError("O OpenRouter não devolveu uma chave válida.")
    return api_key
