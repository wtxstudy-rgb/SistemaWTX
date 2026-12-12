from django.conf import settings

from .base import ChatResult, Provider, ProviderError
from .http import post_json


class OpenAICompatibleProvider(Provider):
    """API de chat completions usada por OpenAI, Mistral e Groq (mesmo formato, endereços diferentes)."""

    url = ""
    max_tokens_field = "max_tokens"

    def extra_headers(self) -> dict:
        return {}

    def chat(self, *, api_key, model, system, user, max_tokens):
        data = post_json(
            self.url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json", **self.extra_headers()},
            body={
                "model": model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                self.max_tokens_field: max_tokens,
            },
        )
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise ProviderError("Resposta do provedor em formato inesperado.")
        if not text.strip():
            raise ProviderError("O provedor devolveu uma resposta vazia.")
        usage = data.get("usage") or {}
        return ChatResult(
            text=text,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            model=data.get("model") or model,
        )


class OpenAIProvider(OpenAICompatibleProvider):
    code = "openai"
    label = "OpenAI (GPT)"
    default_model = "gpt-4o-mini"
    url = "https://api.openai.com/v1/chat/completions"
    max_tokens_field = "max_completion_tokens"


class MistralProvider(OpenAICompatibleProvider):
    code = "mistral"
    label = "Mistral AI"
    default_model = "mistral-small-latest"
    url = "https://api.mistral.ai/v1/chat/completions"


class GroqProvider(OpenAICompatibleProvider):
    code = "groq"
    label = "Groq"
    default_model = "llama-3.3-70b-versatile"
    url = "https://api.groq.com/openai/v1/chat/completions"


class OpenRouterProvider(OpenAICompatibleProvider):
    """Conta do cliente no OpenRouter, conectada por login (OAuth PKCE). Dá acesso a vários modelos com uma chave só."""

    code = "openrouter"
    label = "OpenRouter"
    url = "https://openrouter.ai/api/v1/chat/completions"

    @property
    def default_model(self):
        return settings.OPENROUTER_DEFAULT_MODEL

    def extra_headers(self):
        headers = {"X-Title": settings.OPENROUTER_APP_NAME}
        if settings.OPENROUTER_APP_URL:
            headers["HTTP-Referer"] = settings.OPENROUTER_APP_URL
        return headers
