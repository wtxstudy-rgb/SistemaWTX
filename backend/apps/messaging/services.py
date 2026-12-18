import logging
import time
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from apps.crm.models import Contact

from .backends import get_sender
from .models import Campaign, Channel, ContactConsent, Kind, Message, MessageTemplate
from .phone import normalize_phone
from .rendering import render, uses_variable
from .tokens import unsubscribe_url

log = logging.getLogger("wtx.messaging")

STALE_AFTER = timedelta(minutes=10)


class MessagingError(Exception):
    """Erro de regra de negócio com mensagem pronta para o usuário."""


# ---------------------------------------------------------------- plano e limites

def _plan_features(company) -> dict:
    from apps.ai.services import plan_for

    plan = plan_for(company)
    return plan.features if plan else {}


def channel_allowed(company, channel: str) -> bool:
    features = _plan_features(company)
    return bool(features.get("messaging_sms" if channel == Channel.SMS else "messaging"))


def daily_limit(company, channel: str) -> int:
    key = "SMS_DAILY_LIMIT" if channel == Channel.SMS else "EMAIL_DAILY_LIMIT"
    custom = _plan_features(company).get(f"messaging_{channel}_daily")
    return int(custom) if isinstance(custom, int) and custom > 0 else int(settings.MESSAGING[key])


def used_today(company, channel: str) -> int:
    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    return Message.objects.filter(company=company, channel=channel, created_at__gte=start).count()


def usage(company) -> dict:
    return {
        channel: {"allowed": channel_allowed(company, channel), "limit": daily_limit(company, channel), "used": used_today(company, channel)}
        for channel in (Channel.EMAIL, Channel.SMS)
    }


def ensure_capacity(company, channel: str, needed: int = 1):
    if not channel_allowed(company, channel):
        name = "SMS" if channel == Channel.SMS else "e-mail"
        raise MessagingError(f"O plano da sua empresa não inclui envio de {name}.")
    limit, used = daily_limit(company, channel), used_today(company, channel)
    if used + needed > limit:
        raise MessagingError(f"Limite diário de {limit} mensagens atingido ({used} já usadas hoje, {needed} pedidas). Tente amanhã ou fale com o suporte.")


# ---------------------------------------------------------------- montagem

def _first_name(name: str) -> str:
    return (name or "").split(" ")[0]


def _values(company, contact, to) -> dict:
    values = {"empresa": company.name, "nome": "", "primeiro_nome": "", "email": "", "telefone": "", "link_descadastro": ""}
    if contact is not None:
        values.update(nome=contact.name, primeiro_nome=_first_name(contact.name), email=contact.email, telefone=contact.phone,
                      link_descadastro=unsubscribe_url(contact.pk))
    return values


def _destination(channel, contact, to):
    if to is None and contact is not None:
        to = contact.email if channel == Channel.EMAIL else contact.phone
    if not to:
        raise MessagingError("O contato não tem " + ("e-mail." if channel == Channel.EMAIL else "telefone."))
    if channel == Channel.SMS:
        to = normalize_phone(to)
        if not to:
            raise MessagingError("Telefone inválido.")
        return to
    try:
        validate_email(to)
    except DjangoValidationError:
        raise MessagingError("E-mail inválido.") from None
    return to


def _footer_text(channel, url):
    return f"\n\n--\nPara não receber mais e-mails: {url}" if channel == Channel.EMAIL else f" Sair: {url}"


def build_message(company, template, *, to=None, contact=None, kind=Kind.TRANSACTIONAL, campaign=None, scheduled_at=None) -> Message:
    """Monta (sem salvar) a mensagem pronta. Valida destino e regras de promoção."""
    if template.company_id != company.pk or (contact is not None and contact.company_id != company.pk):
        raise MessagingError("Modelo ou contato não pertence à sua empresa.")
    channel = template.channel
    if kind == Kind.PROMO:
        if contact is None:
            raise MessagingError("Promoção só pode ser enviada a contatos do CRM com autorização.")
        consent = ContactConsent.objects.filter(contact=contact).first()
        if not (consent and consent.allows(channel)):
            raise MessagingError("Este contato não autorizou receber promoções por este canal.")
    elif contact is not None:
        consent = ContactConsent.objects.filter(contact=contact).only("unsubscribed_at").first()
        if consent and consent.unsubscribed_at and kind == Kind.ALERT:
            raise MessagingError("Este contato pediu para não receber mensagens.")
    to = _destination(channel, contact, to)
    values = _values(company, contact, to)
    body = render(template.body, values)
    html_body = render(template.html_body, values, escape_html=True) if template.html_body else ""
    if kind == Kind.PROMO and contact is not None and not (
        uses_variable(template.body, "link_descadastro") or uses_variable(template.html_body, "link_descadastro")
    ):
        url = values["link_descadastro"]
        body += _footer_text(channel, url)
        if html_body:
            html_body += f'<p style="font-size:12px;color:#666">Para não receber mais e-mails, <a href="{url}">clique aqui</a>.</p>'
    return Message(
        company=company, channel=channel, kind=kind, to=to, contact=contact, campaign=campaign,
        subject=render(template.subject, values)[:200] if channel == Channel.EMAIL else "",
        body=body, html_body=html_body if channel == Channel.EMAIL else "", scheduled_at=scheduled_at or timezone.now(),
    )


def queue_message(company, template, **kwargs) -> Message:
    ensure_capacity(company, template.channel)
    message = build_message(company, template, **kwargs)
    message.save()
    return message


def queue_campaign(campaign: Campaign) -> dict:
    company = campaign.company
    template = campaign.template
    channel = template.channel
    contacts = Contact.objects.for_company(company)
    if campaign.audience_stage:
        contacts = contacts.filter(stage=campaign.audience_stage)
    if campaign.audience_kind:
        contacts = contacts.filter(kind=campaign.audience_kind)
    messages, skipped = [], 0
    for contact in contacts.select_related("messaging_consent").iterator():
        try:
            messages.append(build_message(company, template, contact=contact, kind=campaign.kind, campaign=campaign, scheduled_at=campaign.scheduled_at))
        except MessagingError:
            skipped += 1
    if not messages:
        raise MessagingError("Nenhum contato pode receber esta campanha (sem autorização, sem e-mail/telefone ou fora do público).")
    with transaction.atomic():
        # Trava contra clique duplo / duas abas: só uma chamada passa de rascunho para "na fila".
        if Campaign.objects.filter(pk=campaign.pk, status=Campaign.Status.DRAFT).update(status=Campaign.Status.QUEUED) != 1:
            raise MessagingError("Esta campanha já foi enviada para a fila.")
        ensure_capacity(company, channel, len(messages))
        Message.objects.bulk_create(messages, batch_size=500)
        Campaign.objects.filter(pk=campaign.pk).update(queued_count=len(messages), skipped_count=skipped, queued_at=timezone.now())
    campaign.refresh_from_db()
    return {"queued": len(messages), "skipped": skipped}


# ---------------------------------------------------------------- descadastro e consentimento

def unsubscribe_contact(contact: Contact) -> None:
    consent, _ = ContactConsent.objects.get_or_create(contact=contact, defaults={"company": contact.company})
    consent.unsubscribed_at = timezone.now()
    consent.save(update_fields=["unsubscribed_at", "updated_at"])


def set_consent(contact: Contact, *, email_promo: bool, sms_promo: bool, source: str) -> ContactConsent:
    consent, _ = ContactConsent.objects.get_or_create(contact=contact, defaults={"company": contact.company})
    consent.email_promo, consent.sms_promo, consent.source = email_promo, sms_promo, source[:200]
    if email_promo or sms_promo:
        consent.consented_at = timezone.now()
        consent.unsubscribed_at = None  # nova autorização explícita
    consent.save()
    return consent


# ---------------------------------------------------------------- fila

def _company_can_send(company, channel) -> bool:
    return bool(company.is_active and channel_allowed(company, channel))


def _send_one(message: Message) -> None:
    max_attempts = settings.MESSAGING["MAX_ATTEMPTS"]
    skip = None
    if not _company_can_send(message.company, message.channel):
        skip = "plano sem acesso a este canal ou empresa inativa"
    elif message.kind != Kind.TRANSACTIONAL and message.contact_id:
        consent = ContactConsent.objects.filter(contact_id=message.contact_id).first()
        if message.kind == Kind.PROMO and not (consent and consent.allows(message.channel)):
            skip = "contato descadastrado ou sem autorização"
        elif consent and consent.unsubscribed_at:
            skip = "contato descadastrado"
    if skip:
        message.status, message.error = Message.Status.SKIPPED, skip
        message.save()
        return
    sender = get_sender(message.channel)
    message.backend = sender.name
    message.attempts += 1
    try:
        sender.send(message)
    except Exception as exc:  # noqa: BLE001 — qualquer falha vira nova tentativa ou falha registrada
        message.error = f"{type(exc).__name__}: {exc}"[:500]
        if message.attempts >= max_attempts:
            message.status = Message.Status.FAILED
        else:
            message.status = Message.Status.QUEUED
            message.scheduled_at = timezone.now() + timedelta(seconds=60 * 2 ** message.attempts)
        log.warning("falha ao enviar mensagem %s (tentativa %s): %s", message.pk, message.attempts, type(exc).__name__)
    else:
        message.status, message.sent_at, message.error = Message.Status.SENT, timezone.now(), ""
    message.save()


def recover_stale() -> int:
    """Mensagem presa em 'Enviando' (processo caiu no meio): NÃO reenvia sozinho, para não duplicar SMS/e-mail.
    Marca como falha; o usuário confere e reenvia pela tela de histórico."""
    now = timezone.now()
    return Message.objects.filter(status=Message.Status.SENDING, updated_at__lt=now - STALE_AFTER).update(
        status=Message.Status.FAILED, updated_at=now,
        error="O servidor foi reiniciado durante o envio. Confira com o destinatário antes de reenviar.",
    )


def process_queue(limit: int = 50) -> dict:
    """Envia até `limit` mensagens vencidas. Vários processos podem rodar juntos: cada mensagem é reservada
    por um UPDATE condicional (fila -> enviando), então ninguém envia a mesma duas vezes."""
    recover_stale()
    now = timezone.now()
    ids = list(Message.objects.filter(status=Message.Status.QUEUED, scheduled_at__lte=now).order_by("scheduled_at").values_list("pk", flat=True)[:limit])
    counts = {"sent": 0, "failed": 0, "queued": 0, "skipped": 0}
    for pk in ids:
        if Message.objects.filter(pk=pk, status=Message.Status.QUEUED).update(status=Message.Status.SENDING, updated_at=timezone.now()) != 1:
            continue  # outro worker pegou
        message = Message.objects.select_related("company", "company__subscription__plan").get(pk=pk)
        _send_one(message)
        counts[message.status] = counts.get(message.status, 0) + 1
        per_min = settings.MESSAGING["SMS_PER_MINUTE" if message.channel == Channel.SMS else "EMAIL_PER_MINUTE"]
        if per_min and message.status == Message.Status.SENT:
            time.sleep(60 / per_min)  # ritmo: protege a reputação do remetente
    return counts
