"""Envio de e-mail por API HTTPS (Brevo).

Serviços gratuitos como o plano free do Render bloqueiam as portas SMTP (25, 465 e 587), então o
e-mail de recuperação de senha precisa sair por HTTPS. Configure:
  EMAIL_BACKEND=apps.core.email_backends.BrevoEmailBackend
  BREVO_API_KEY=<chave da API v3>
  DEFAULT_FROM_EMAIL=WTX Intelligence <remetente-verificado@seudominio.com>
O remetente precisa estar verificado na Brevo.
"""
import logging
from email.utils import parseaddr

import httpx
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends.base import BaseEmailBackend

log = logging.getLogger("wtx.email")
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


class BrevoEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        key = getattr(settings, "BREVO_API_KEY", "")
        if not key:
            if self.fail_silently:
                return 0
            raise ImproperlyConfigured("BREVO_API_KEY não configurada.")
        sent = 0
        for message in email_messages:
            name, address = parseaddr(message.from_email or settings.DEFAULT_FROM_EMAIL)
            payload = {
                "sender": {"email": address, **({"name": name} if name else {})},
                "to": [{"email": to} for to in message.to],
                "subject": message.subject,
                "textContent": message.body,
            }
            html = next((content for content, mimetype in getattr(message, "alternatives", []) if mimetype == "text/html"), "")
            if html:
                payload["htmlContent"] = html
            # Cabeçalhos próprios (ex.: List-Unsubscribe das promoções) e Reply-To.
            if headers := {k: v for k, v in message.extra_headers.items() if k.lower() != "reply-to"}:
                payload["headers"] = headers
            if message.reply_to:
                payload["replyTo"] = {"email": parseaddr(message.reply_to[0])[1]}
            try:
                response = httpx.post(BREVO_URL, json=payload, headers={"api-key": key, "accept": "application/json"}, timeout=15)
            except httpx.HTTPError as exc:
                log.error("Brevo: falha de rede (%s)", exc.__class__.__name__)
                if not self.fail_silently:
                    raise
                continue
            if response.status_code == 201:
                sent += 1
                continue
            # a resposta da Brevo não contém segredos; guardamos só o começo para diagnóstico
            log.error("Brevo recusou o envio: HTTP %s %s", response.status_code, response.text[:300])
            if not self.fail_silently:
                raise RuntimeError(f"A Brevo recusou o envio (HTTP {response.status_code}): {response.text[:200]}")
        return sent
