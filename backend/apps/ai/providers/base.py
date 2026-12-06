from dataclasses import dataclass


class ProviderError(Exception):
    """Falha ao consultar um provedor. A mensagem é segura para exibir ao usuário (sem chaves)."""


class ProviderAuthError(ProviderError):
    """Chave inválida, expirada ou sem permissão."""


class ProviderUnavailable(ProviderError):
    """Indisponibilidade temporária: rede, tempo esgotado, cota ou erro 5xx."""


@dataclass
class ChatResult:
    text: str
    input_tokens: int
    output_tokens: int
    model: str


class Provider:
    code = ""
    label = ""
    default_model = ""
    needs_key = True

    def chat(self, *, api_key: str, model: str, system: str, user: str, max_tokens: int) -> ChatResult:
        raise NotImplementedError
