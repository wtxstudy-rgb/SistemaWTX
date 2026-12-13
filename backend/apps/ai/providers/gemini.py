from urllib.parse import quote

from .base import ChatResult, Provider, ProviderError
from .http import post_json


class GeminiProvider(Provider):
    code = "gemini"
    label = "Google (Gemini)"
    default_model = "gemini-3.5-flash-lite"
    base = "https://generativelanguage.googleapis.com/v1beta/models"

    def chat(self, *, api_key, model, system, user, max_tokens):
        data = post_json(
            f"{self.base}/{quote(model, safe='')}:generateContent",
            # A chave vai no cabeçalho, nunca na URL (URLs aparecem em logs).
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            body={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"maxOutputTokens": max_tokens},
            },
        )
        candidates = data.get("candidates") or []
        if not candidates:
            reason = (data.get("promptFeedback") or {}).get("blockReason")
            raise ProviderError("Conteúdo bloqueado pelo provedor." if reason else "O provedor devolveu uma resposta vazia.")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts)
        if not text.strip():
            raise ProviderError("O provedor devolveu uma resposta vazia.")
        usage = data.get("usageMetadata") or {}
        return ChatResult(
            text=text,
            input_tokens=int(usage.get("promptTokenCount", 0)),
            output_tokens=int(usage.get("candidatesTokenCount", 0)),
            model=data.get("modelVersion") or model,
        )
