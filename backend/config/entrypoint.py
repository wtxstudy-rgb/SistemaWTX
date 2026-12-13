"""Escolhe o módulo de configurações: produção por padrão; desenvolvimento só com DJANGO_DEBUG ligado.

Uma variável DJANGO_SETTINGS_MODULE já definida no ambiente sempre vence (uso de emergência/testes).
"""
import os


def default_settings_module() -> str:
    debug = os.environ.get("DJANGO_DEBUG", "0").lower() in ("1", "true", "yes")
    return "config.settings" if debug else "config.production"
