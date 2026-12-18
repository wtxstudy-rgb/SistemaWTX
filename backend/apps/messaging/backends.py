"""Envio de fato. Cada backend recebe uma Message e levanta exceção se falhar.

As credenciais são da plataforma (variáveis de ambiente do Render), nunca da empresa e nunca gravadas no banco.
"""
import base64
import logging
import re
from email.utils import parseaddr

import httpx
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection

from .models import Kind
from .tokens import unsubscribe_url

log = logging.getLogger("wtx.messaging")


class SendError(RuntimeError):
    """Falha de envio com texto seguro para aparecer no histórico (sem segredos)."""


def _cfg() -> dict:
    return settings.MESSAGING


def _display_name(name: str) -> str:
    return re.sub(r'[<>",;\r\n]+', " ", name or "").strip()[:60]


class EmailSender:
    name = "email"

    def send(self, message):
        _, address = parseaddr(settings.DEFAULT_FROM_EMAIL)
        company_name = _display_name(message.company.name)
        from_email = f"{company_name} via WTX <{address}>" if company_name else settings.DEFAULT_FROM_EMAIL
        headers = {}
        if message.kind == Kind.PROMO and message.contact_id:
            url = unsubscribe_url(message.contact_id)
            headers["List-Unsubscribe"] = f"<{url}>"
            headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        mail = EmailMultiAlternatives(
            subject=message.subject, body=message.body, from_email=from_email, to=[message.to],
            headers=headers, connection=get_connection(),
        )
        if message.html_body:
            mail.attach_alternative(message.html_body, "text/html")
        mail.send(fail_silently=False)


class ConsoleSmsSender:
    """Só para desenvolvimento: registra no log e NÃO envia. Em produção é recusado, para o histórico não mentir."""

    name = "console"

    def send(self, message):
        if not settings.DEBUG:
            raise SendError("SMS não configurado: defina SMS_PROVIDER (twilio ou brevo) no servidor.")
        log.info("SMS (simulado) para %s", message.to)


def _post(url, *, headers, json=None, data=None):
    try:
        response = httpx.post(url, headers=headers, json=json, data=data, timeout=20)
    except httpx.HTTPError as exc:
        raise SendError(f"Falha de rede ao falar com o provedor ({exc.__class__.__name__}).") from exc
    if response.status_code >= 300:
        raise SendError(f"O provedor recusou o envio (HTTP {response.status_code}): {response.text[:200]}")


class TwilioSmsSender:
    name = "twilio"

    def send(self, message):
        cfg = _cfg()
        sid, token, sender = cfg["TWILIO_ACCOUNT_SID"], cfg["TWILIO_AUTH_TOKEN"], cfg["TWILIO_FROM"]
        if not (sid and token and sender):
            raise SendError("Twilio não configurado no servidor.")
        data = {"To": message.to, "Body": message.body}
        data["MessagingServiceSid" if sender.startswith("MG") else "From"] = sender  # "MG..." = Messaging Service
        auth = base64.b64encode(f"{sid}:{token}".encode()).decode()
        _post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json", headers={"Authorization": f"Basic {auth}"}, data=data)


class BrevoSmsSender:
    name = "brevo-sms"

    def send(self, message):
        cfg = _cfg()
        if not cfg["BREVO_API_KEY"]:
            raise SendError("Brevo não configurado no servidor.")
        _post(
            "https://api.brevo.com/v3/transactionalSMS/sms",
            headers={"api-key": cfg["BREVO_API_KEY"], "accept": "application/json"},
            json={
                "sender": cfg["BREVO_SMS_SENDER"],  # até 11 caracteres alfanuméricos
                "recipient": message.to.lstrip("+"),
                "content": message.body,
                "type": "marketing" if message.kind == Kind.PROMO else "transactional",
            },
        )


SMS_SENDERS = {"console": ConsoleSmsSender, "twilio": TwilioSmsSender, "brevo": BrevoSmsSender}


def sms_provider() -> str:
    provider = _cfg().get("SMS_PROVIDER", "console")
    return provider if provider in SMS_SENDERS else "console"


def sms_configured() -> bool:
    provider = sms_provider()
    cfg = _cfg()
    if provider == "twilio":
        return bool(cfg["TWILIO_ACCOUNT_SID"] and cfg["TWILIO_AUTH_TOKEN"] and cfg["TWILIO_FROM"])
    if provider == "brevo":
        return bool(cfg["BREVO_API_KEY"])
    return bool(settings.DEBUG)


def email_configured() -> bool:
    if settings.DEBUG:
        return True
    return "console" not in settings.EMAIL_BACKEND and "locmem" not in settings.EMAIL_BACKEND


def get_sender(channel: str):
    return EmailSender() if channel == "email" else SMS_SENDERS[sms_provider()]()
