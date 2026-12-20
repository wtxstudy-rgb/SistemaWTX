"""Link de descadastro: o contato é identificado por um token assinado (não dá para forjar nem adivinhar)."""
from django.conf import settings
from django.core import signing

SALT = "wtx.messaging.unsubscribe"


def make_token(contact_id: int) -> str:
    return signing.dumps(contact_id, salt=SALT, compress=True)


def read_token(token: str) -> int:
    return signing.loads(token, salt=SALT)  # sem validade: o link precisa funcionar em e-mails antigos


def public_base_url() -> str:
    return (settings.MESSAGING.get("PUBLIC_URL") or "http://localhost:8000").rstrip("/")


def unsubscribe_url(contact_id: int) -> str:
    return f"{public_base_url()}/api/messaging/unsubscribe/{make_token(contact_id)}/"
