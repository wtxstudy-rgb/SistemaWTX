import re


def normalize_phone(raw, default_country="55"):
    """Normaliza para E.164. '(61) 99999-9999' -> '+5561999999999'. Devolve '' se for inválido."""
    if not raw:
        return ""
    raw = str(raw)
    digits = re.sub(r"\D", "", raw)
    if raw.strip().startswith("+"):
        return f"+{digits}" if 10 <= len(digits) <= 15 else ""
    if digits.startswith("00"):
        digits = digits[2:]
        return f"+{digits}" if 10 <= len(digits) <= 15 else ""
    if digits.startswith(default_country) and len(digits) in (12, 13):
        return f"+{digits}"
    if len(digits) in (10, 11):  # DDD + número
        return f"+{default_country}{digits}"
    return ""
