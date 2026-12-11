from rest_framework.exceptions import ValidationError


def int_param(params, name):
    """Lê um filtro numérico da query string. Valor inválido vira 400 (e não erro 500)."""
    value = params.get(name)
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValidationError({name: "Informe um número inteiro."})
