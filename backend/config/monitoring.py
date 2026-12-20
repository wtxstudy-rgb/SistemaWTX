"""Monitoramento de erros (Sentry), opcional: só liga se `SENTRY_DSN` estiver definido.

Privacidade: nada de dados pessoais sai daqui. Sem corpo de requisição, cookies, cabeçalhos, query string, IP nem e-mail;
só o erro, o trecho de código e a rota. Um `before_send` extra limpa o que o SDK ainda possa ter anexado.
"""
import os

_STRIP_REQUEST_KEYS = ("data", "cookies", "headers", "query_string", "env")


def scrub_event(event, hint=None):
    request = event.get("request")
    if isinstance(request, dict):
        for key in _STRIP_REQUEST_KEYS:
            request.pop(key, None)
    event.pop("user", None)
    event.pop("extra", None)
    for crumb in (event.get("breadcrumbs") or {}).get("values", []) if isinstance(event.get("breadcrumbs"), dict) else []:
        crumb.pop("data", None)
    return event


def init_sentry(environ=os.environ):
    """Liga o Sentry quando há DSN. Devolve True se ligou."""
    dsn = (environ.get("SENTRY_DSN") or "").strip()
    if not dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn,
        environment=environ.get("SENTRY_ENVIRONMENT", "production"),
        release=environ.get("RENDER_GIT_COMMIT") or None,
        send_default_pii=False,
        max_request_body_size="never",
        traces_sample_rate=float(environ.get("SENTRY_TRACES_RATE", "0") or 0),
        before_send=scrub_event,
    )
    return True
