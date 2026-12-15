"""Confirmação de e-mail: link assinado enviado no cadastro (e quando o e-mail de um usuário é trocado).

O link prova que quem se cadastrou consegue abrir a caixa de entrada daquele endereço. O token é assinado com a
SECRET_KEY, vale por 7 dias e carrega o e-mail: se o endereço mudar depois, o link antigo deixa de valer.
"""
import logging
from urllib.parse import urlparse

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail

SALT = "wtx.email-verification"
MAX_AGE_SECONDS = 7 * 24 * 3600

log = logging.getLogger("wtx.security")


def make_token(user) -> str:
    return signing.dumps({"uid": user.pk, "email": user.email}, salt=SALT)


def read_token(token: str) -> dict:
    """Devolve o conteúdo do token ou levanta `signing.BadSignature` (inclui `SignatureExpired`)."""
    data = signing.loads(token, salt=SALT, max_age=MAX_AGE_SECONDS)
    if not isinstance(data, dict) or "uid" not in data or "email" not in data:
        raise signing.BadSignature("conteúdo inesperado")
    return data


def frontend_origin() -> str:
    """Endereço do site (sem caminho) para montar o link: o mesmo usado na recuperação de senha, ou a 1ª origem HTTPS do CORS."""
    explicit = getattr(settings, "PASSWORD_RESET_FRONTEND_URL", "").strip()
    if explicit:
        parts = urlparse(explicit)
        if parts.scheme and parts.netloc:
            return f"{parts.scheme}://{parts.netloc}"
    origins = list(getattr(settings, "CORS_ALLOWED_ORIGINS", []))
    for origin in origins:
        if origin.startswith("https://"):
            return origin.rstrip("/")
    return origins[0].rstrip("/") if origins else ""  # desenvolvimento: http://localhost:5173


def send_verification_email(user) -> bool:
    """Envia o link de confirmação. Devolve False (sem levantar erro) se não foi possível enviar."""
    origin = frontend_origin()
    if not origin:
        log.error("Confirmação de e-mail sem URL do frontend: defina PASSWORD_RESET_FRONTEND_URL ou CORS_ALLOWED_ORIGINS.")
        return False
    # O token vai no fragmento (#): não é enviado ao servidor HTTP nem aparece no cabeçalho Referer.
    link = f"{origin}/confirmar-email#token={make_token(user)}"
    try:
        send_mail(
            "Confirme seu e-mail — WTX Intelligence",
            "Para liberar todos os recursos da sua conta, confirme que este e-mail é seu abrindo o link abaixo "
            f"(vale por 7 dias):\n\n{link}\n\nSe você não criou uma conta na WTX Intelligence, ignore esta mensagem.",
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )
    except Exception:
        log.exception("Falha ao enviar e-mail de confirmação.")
        return False
    return True
