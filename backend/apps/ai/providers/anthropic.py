from .base import ChatResult, Provider, ProviderError
from .http import post_json


class AnthropicProvider(Provider):
    code = "anthropic"
    label = "Anthropic (Claude)"
    default_model = "claude-haiku-5-5"
    url = "https://api.anthropic.com/v1/messages"

    def chat(self, *, api_key, model, system, user, max_tokens):
        data = post_json(
            self.url,
            headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"},
            body={
                "model": model,
                "max_tokens": max_tokens,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
        )
        try:
            text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        except (KeyError, TypeError, AttributeError):
            raise ProviderError("Resposta do provedor em formato inesperado.")
        if not text.strip():
            raise ProviderError("O provedor devolveu uma resposta vazia.")
        usage = data.get("usage") or {}
        return ChatResult(
            text=text,
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            model=data.get("model") or model,
        )
