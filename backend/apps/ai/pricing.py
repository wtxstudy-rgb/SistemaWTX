from decimal import Decimal

# USD por 1 milhão de tokens (entrada, saída). Valores APROXIMADOS e sujeitos a mudança: confirme na tabela oficial
# de cada provedor. Modelos fora da tabela (por exemplo os da Anthropic) ficam sem estimativa até o administrador
# informar os preços na configuração do provedor.
KNOWN_PRICES = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.8-flash": (0.75, 3.75),
    "mistral-small-latest": (0.20, 0.60),
    "mistral-large-latest": (2.00, 6.00),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
}


def estimate_cost(provider: str, model: str, input_tokens: int, output_tokens: int, credential=None):
    """Devolve (custo_em_usd, custo_conhecido). Sem preço conhecido, o custo é 0 e `conhecido` é False."""
    if provider == "mock":
        return Decimal("0"), True
    price_in = price_out = None
    if credential is not None and credential.input_price_per_mtok is not None and credential.output_price_per_mtok is not None:
        price_in, price_out = float(credential.input_price_per_mtok), float(credential.output_price_per_mtok)
    elif model in KNOWN_PRICES:
        price_in, price_out = KNOWN_PRICES[model]
    if price_in is None:
        return Decimal("0"), False
    cost = (Decimal(str(price_in)) * input_tokens + Decimal(str(price_out)) * output_tokens) / Decimal(1_000_000)
    return cost.quantize(Decimal("0.000001")), True
