from django.conf import settings

from .anthropic import AnthropicProvider
from .base import ChatResult, Provider, ProviderAuthError, ProviderError, ProviderUnavailable
from .gemini import GeminiProvider
from .mock import MockProvider
from .openai_compat import GroqProvider, MistralProvider, OpenAIProvider, OpenRouterProvider

__all__ = [
    "ChatResult", "Provider", "ProviderError", "ProviderAuthError", "ProviderUnavailable",
    "REAL_PROVIDERS", "get_provider", "available_provider_codes",
]

REAL_PROVIDERS: dict[str, Provider] = {
    p.code: p for p in [OpenAIProvider(), AnthropicProvider(), GeminiProvider(), MistralProvider(), GroqProvider(), OpenRouterProvider()]
}
_MOCK = MockProvider()


def get_provider(code: str) -> Provider:
    if code == "mock":
        return _MOCK
    return REAL_PROVIDERS[code]


def available_provider_codes() -> list[str]:
    codes = list(REAL_PROVIDERS)
    if settings.AI_ALLOW_MOCK:
        codes.append("mock")
    return codes
