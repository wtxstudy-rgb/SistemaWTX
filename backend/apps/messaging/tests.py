from datetime import timedelta
from unittest import mock

import httpx
import pytest
from django.core import mail
from django.utils import timezone

from apps.core.testing import client_for, make_company, make_user
from apps.crm.models import Contact

from . import services
from .backends import BrevoSmsSender, TwilioSmsSender
from .models import Campaign, ContactConsent, Message, MessageTemplate
from .phone import normalize_phone
from .rendering import render
from .tokens import make_token, unsubscribe_url


@pytest.fixture(autouse=True)
def fast(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.MESSAGING = {
        **settings.MESSAGING, "EMAIL_PER_MINUTE": 0, "SMS_PER_MINUTE": 0, "MAX_ATTEMPTS": 2,
        "PUBLIC_URL": "https://api.exemplo.com.br", "SMS_PROVIDER": "console",
    }


@pytest.fixture
def co(db):
    company = make_company("Loja Alfa", plan="enterprise")
    return company


@pytest.fixture
def admin(co):
    return make_user(co, "adm@alfa.com")


def contact(company, name="Ana Souza", email="ana@x.com", phone="(61) 99999-9999", **kw):
    return Contact.objects.create(company=company, name=name, email=email, phone=phone, **kw)


def template(company, name="Boas-vindas", channel="email", **kw):
    data = {"subject": "Oi, {{ primeiro_nome }}", "body": "Olá {{ nome }}, aqui é a {{ empresa }}."} if channel == "email" else {"body": "{{ primeiro_nome }}, seu horário é amanhã."}
    return MessageTemplate.objects.get_or_create(company=company, name=name, defaults={"channel": channel, **data, **kw})[0]


def consent(c, email=True, sms=False):
    return services.set_consent(c, email_promo=email, sms_promo=sms, source="formulário do site")


# ---------------------------------------------------------------- texto e telefone

def test_render_only_simple_variables_and_no_object_access():
    values = {"nome": "Ana", "empresa": "Alfa"}
    assert render("Oi {{ nome }} {{nome}}", values) == "Oi Ana Ana"
    # nada de navegar em objetos nem executar lógica do motor do Django
    # fica como texto inerte: nenhum dado é lido nem lógica é executada
    assert render("{{ contact.company.name }}{% if 1 %}x{% endif %}", values) == "{{ contact.company.name }}{% if 1 %}x{% endif %}"
    assert render("{{ desconhecida }}", values) == ""


def test_render_escapes_html_and_strips_newlines():
    assert render("<p>{{ nome }}</p>", {"nome": "<script>x</script>"}, escape_html=True) == "<p>&lt;script&gt;x&lt;/script&gt;</p>"
    assert "\n" not in render("{{ nome }}", {"nome": "a\r\nBcc: x@y.com"})


def test_normalize_phone():
    assert normalize_phone("(61) 99999-9999") == "+5561999999999"
    assert normalize_phone("5561999999999") == "+5561999999999"
    assert normalize_phone("123") == ""


# ---------------------------------------------------------------- envio

def test_transactional_email_is_sent_with_company_name(co):
    c = contact(co)
    services.queue_message(co, template(co), contact=c)
    assert services.process_queue() == {"sent": 1, "failed": 0, "queued": 0, "skipped": 0}
    assert len(mail.outbox) == 1
    sent = mail.outbox[0]
    assert sent.subject == "Oi, Ana" and "Loja Alfa" in sent.body and sent.to == ["ana@x.com"]
    assert "Loja Alfa via WTX" in sent.from_email
    message = Message.objects.get()
    assert message.status == "sent" and message.sent_at


def test_retry_with_backoff_then_fail(co):
    services.queue_message(co, template(co, "SMS", "sms"), contact=contact(co))
    with mock.patch("apps.messaging.backends.ConsoleSmsSender.send", side_effect=RuntimeError("modem off")):
        services.process_queue()
        m = Message.objects.get()
        assert m.status == "queued" and m.attempts == 1 and m.scheduled_at > timezone.now()
        assert services.process_queue()["sent"] == 0  # ainda não venceu
        Message.objects.update(scheduled_at=timezone.now() - timedelta(seconds=1))
        services.process_queue()
    m.refresh_from_db()
    assert m.status == "failed" and "modem off" in m.error


def test_console_sms_is_refused_in_production(co, settings):
    settings.DEBUG = False
    services.queue_message(co, template(co, "SMS", "sms"), contact=contact(co))
    for _ in range(2):
        Message.objects.update(scheduled_at=timezone.now() - timedelta(seconds=1))
        services.process_queue()
    m = Message.objects.get()
    assert m.status == "failed" and "SMS não configurado" in m.error  # nunca finge que enviou


def test_message_already_claimed_is_not_sent_twice(co):
    services.queue_message(co, template(co), contact=contact(co))
    Message.objects.update(status="sending")  # outro worker já reservou
    assert services.process_queue() == {"sent": 0, "failed": 0, "queued": 0, "skipped": 0}
    assert len(mail.outbox) == 0


def test_stale_sending_is_failed_not_resent(co):
    services.queue_message(co, template(co), contact=contact(co))
    Message.objects.update(status="sending", updated_at=timezone.now() - timedelta(minutes=30))
    services.process_queue()
    m = Message.objects.get()
    assert m.status == "failed" and "reiniciado" in m.error and len(mail.outbox) == 0


def test_inactive_company_or_lapsed_plan_skips(co):
    services.queue_message(co, template(co), contact=contact(co))
    co.is_active = False
    co.save()
    services.process_queue()
    assert Message.objects.get().status == "skipped" and len(mail.outbox) == 0


# ---------------------------------------------------------------- promoções e consentimento

def test_promo_requires_consent(co):
    c = contact(co)
    with pytest.raises(services.MessagingError, match="autorizou"):
        services.queue_message(co, template(co), contact=c, kind="promo")
    consent(c, email=True)
    m = services.queue_message(co, template(co), contact=c, kind="promo")
    assert "Para não receber mais e-mails: https://api.exemplo.com.br/api/messaging/unsubscribe/" in m.body


def test_consent_is_per_channel(co):
    c = contact(co)
    consent(c, email=True, sms=False)
    with pytest.raises(services.MessagingError):
        services.queue_message(co, template(co, "SMS", "sms"), contact=c, kind="promo")


def test_campaign_only_reaches_consented_and_audience(co):
    a, b, d = contact(co, "A", "a@x.com", stage="won"), contact(co, "B", "b@x.com"), contact(co, "D", "")
    consent(a), consent(d)  # D autorizou mas não tem e-mail; B não autorizou
    campaign = Campaign.objects.create(company=co, name="Black", template=template(co), kind="promo")
    result = services.queue_campaign(campaign)
    assert result == {"queued": 1, "skipped": 2}
    assert Message.objects.get().to == "a@x.com"
    campaign.refresh_from_db()
    assert campaign.status == "queued" and campaign.queued_count == 1
    with pytest.raises(services.MessagingError, match="já foi enviada"):
        services.queue_campaign(Campaign.objects.get(pk=campaign.pk))
    assert Message.objects.count() == 1


def test_campaign_audience_stage_filter(co):
    won, new = contact(co, "W", "w@x.com", stage="won"), contact(co, "N", "n@x.com")
    consent(won), consent(new)
    campaign = Campaign.objects.create(company=co, name="C", template=template(co), audience_stage="won")
    services.queue_campaign(campaign)
    assert list(Message.objects.values_list("to", flat=True)) == ["w@x.com"]


def test_unsubscribe_after_queueing_is_respected_at_send_time(co):
    c = contact(co)
    consent(c)
    services.queue_message(co, template(co), contact=c, kind="promo")
    services.unsubscribe_contact(c)
    services.process_queue()
    assert Message.objects.get().status == "skipped" and len(mail.outbox) == 0


def test_new_explicit_consent_reverts_unsubscribe(co):
    c = contact(co)
    services.unsubscribe_contact(c)
    consent(c)
    assert ContactConsent.objects.get(contact=c).unsubscribed_at is None


def test_promo_html_gets_footer_and_escapes_variables(co):
    c = contact(co, name="<b>Hack</b>")
    consent(c)
    t = template(co, "Com HTML", html_body="<p>{{ nome }}</p>")
    m = services.queue_message(co, t, contact=c, kind="promo")
    assert "&lt;b&gt;Hack" in m.html_body and "clique aqui" in m.html_body


# ---------------------------------------------------------------- limites e plano

def test_daily_limit_blocks_extra_messages(co, settings):
    settings.MESSAGING["EMAIL_DAILY_LIMIT"] = 2
    c, t = contact(co), template(co)
    services.queue_message(co, t, contact=c)
    services.queue_message(co, t, contact=c)
    with pytest.raises(services.MessagingError, match="Limite diário"):
        services.queue_message(co, t, contact=c)


def test_campaign_over_daily_limit_is_rejected_without_partial_send(co, settings):
    settings.MESSAGING["EMAIL_DAILY_LIMIT"] = 1
    for i in range(3):
        consent(contact(co, f"P{i}", f"p{i}@x.com"))
    campaign = Campaign.objects.create(company=co, name="C", template=template(co))
    with pytest.raises(services.MessagingError, match="Limite diário"):
        services.queue_campaign(campaign)
    assert Message.objects.count() == 0 and Campaign.objects.get().status == "draft"


def test_plan_without_sms_feature_cannot_send_sms(db):
    company = make_company("Prof", plan="professional")
    with pytest.raises(services.MessagingError, match="não inclui envio de SMS"):
        services.queue_message(company, template(company, "SMS", "sms"), contact=contact(company))


def test_cross_company_template_or_contact_is_refused(co):
    other = make_company("Outra", plan="enterprise")
    with pytest.raises(services.MessagingError):
        services.queue_message(co, template(other, "X"), contact=contact(co))
    with pytest.raises(services.MessagingError):
        services.queue_message(co, template(co), contact=contact(other))


# ---------------------------------------------------------------- descadastro público

def test_unsubscribe_get_only_confirms_post_unsubscribes(co, client):
    c = contact(co)
    consent(c)
    url = unsubscribe_url(c.pk).replace("https://api.exemplo.com.br", "")
    r = client.get(url)
    assert r.status_code == 200 and b"Confirmar" in r.content
    assert not ContactConsent.objects.get(contact=c).unsubscribed_at  # pré-visualizador de e-mail não descadastra
    assert client.post(url).status_code == 200
    assert ContactConsent.objects.get(contact=c).unsubscribed_at


def test_unsubscribe_rejects_forged_token(co, client):
    assert client.post("/api/messaging/unsubscribe/token-falso/").status_code == 400
    assert client.post("/api/messaging/unsubscribe/" + make_token(1)[:-3] + "abc/").status_code == 400


# ---------------------------------------------------------------- API

def test_api_requires_plan_feature(db):
    starter = make_company("Peq", plan="starter")
    user = make_user(starter, "u@peq.com")
    assert client_for(user).get("/api/messaging/templates/").status_code == 403


def test_api_tenant_isolation(co, admin):
    other = make_company("Outra", plan="enterprise")
    other_admin = make_user(other, "adm@outra.com")
    mine = template(co)
    their_contact = contact(other)
    their_template = template(other, "Deles")
    services.queue_message(other, their_template, contact=their_contact)
    c = client_for(admin)
    assert [t["id"] for t in c.get("/api/messaging/templates/").data["results"]] == [mine.id]
    assert c.get(f"/api/messaging/templates/{their_template.id}/").status_code == 404
    assert c.get("/api/messaging/messages/").data["count"] == 0
    assert c.get("/api/messaging/audience/").data["count"] == 0
    r = c.post("/api/messaging/send/", {"template": mine.id, "contact": their_contact.id}, format="json")
    assert r.status_code == 400  # contato de outra empresa é tratado como inexistente
    r = c.post("/api/messaging/send/", {"template": their_template.id, "contact": contact(co).id}, format="json")
    assert r.status_code == 400
    assert c.post(f"/api/messaging/audience/{their_contact.id}/consent/", {"email_promo": True, "sms_promo": False, "source": "x"}, format="json").status_code == 404
    assert client_for(other_admin).get("/api/messaging/templates/").data["count"] == 1


def test_api_roles(co):
    viewer = client_for(make_user(co, "v@a.com", role="viewer"))
    staff = client_for(make_user(co, "s@a.com", role="staff"))
    t = template(co)
    assert viewer.get("/api/messaging/templates/").status_code == 200
    body = {"name": "N", "channel": "email", "subject": "s", "body": "b"}
    assert viewer.post("/api/messaging/templates/", body, format="json").status_code == 403
    assert staff.post("/api/messaging/templates/", body, format="json").status_code == 403  # modelos: gerente ou acima
    c = contact(co)
    assert staff.post("/api/messaging/send/", {"template": t.id, "contact": c.id}, format="json").status_code == 201
    assert viewer.post("/api/messaging/send/", {"template": t.id, "contact": c.id}, format="json").status_code == 403


def test_api_template_validation(co, admin):
    c = client_for(admin)
    assert c.post("/api/messaging/templates/", {"name": "E", "channel": "email", "subject": "", "body": "b"}, format="json").status_code == 400
    assert c.post("/api/messaging/templates/", {"name": "S", "channel": "sms", "body": "x" * 500}, format="json").status_code == 400
    ok = c.post("/api/messaging/templates/", {"name": "Ok", "channel": "email", "subject": "s", "body": "b"}, format="json")
    assert ok.status_code == 201
    assert c.post("/api/messaging/templates/", {"name": "Ok", "channel": "email", "subject": "s", "body": "b"}, format="json").status_code == 400


def test_api_campaign_flow_preview_enqueue_and_locked_after(co, admin):
    consent(contact(co, "A", "a@x.com"))
    contact(co, "B", "b@x.com")
    t = template(co)
    c = client_for(admin)
    created = c.post("/api/messaging/campaigns/", {"name": "Promo", "kind": "promo", "template": t.id}, format="json")
    assert created.status_code == 201, created.data
    cid = created.data["id"]
    assert c.get(f"/api/messaging/campaigns/{cid}/preview/").data == {"eligible": 1, "skipped": 1}
    assert c.post(f"/api/messaging/campaigns/{cid}/enqueue/").data["queued"] == 1
    assert c.post(f"/api/messaging/campaigns/{cid}/enqueue/").status_code == 400
    assert c.patch(f"/api/messaging/campaigns/{cid}/", {"name": "Outro"}, format="json").status_code == 400
    assert c.delete(f"/api/messaging/campaigns/{cid}/").status_code == 400
    assert c.delete(f"/api/messaging/templates/{t.id}/").status_code == 400  # em uso


def test_api_consent_requires_source_and_bulk(co, admin):
    a, b = contact(co, "A", "a@x.com"), contact(co, "B", "b@x.com")
    c = client_for(admin)
    assert c.post(f"/api/messaging/audience/{a.id}/consent/", {"email_promo": True, "sms_promo": False}, format="json").status_code == 400
    ok = c.post(f"/api/messaging/audience/{a.id}/consent/", {"email_promo": True, "sms_promo": False, "source": "contrato"}, format="json")
    assert ok.status_code == 200 and ok.data["email_promo"] is True
    r = c.post("/api/messaging/audience/bulk-consent/", {"contacts": [a.id, b.id], "email_promo": True, "sms_promo": True, "source": "evento"}, format="json")
    assert r.data == {"updated": 2}
    assert c.get("/api/messaging/audience/?consent=sms").data["count"] == 2


def test_api_requeue_failed_message(co, admin):
    m = Message.objects.create(company=co, channel="email", to="a@x.com", subject="s", body="b", status="failed", attempts=3, error="x")
    c = client_for(admin)
    r = c.post(f"/api/messaging/messages/{m.id}/requeue/")
    assert r.status_code == 200 and r.data["status"] == "queued" and r.data["attempts"] == 0
    assert c.post(f"/api/messaging/messages/{m.id}/requeue/").status_code == 400  # já está na fila


def test_api_status_reports_usage(co, admin):
    services.queue_message(co, template(co), contact=contact(co))
    data = client_for(admin).get("/api/messaging/status/").data
    assert data["usage"]["email"]["used"] == 1 and data["usage"]["sms"]["allowed"] is True
    assert "nome" in data["variables"]


# ---------------------------------------------------------------- provedores (requisições simuladas)

def _ok():
    return httpx.Response(201, request=httpx.Request("POST", "https://x"))


def test_twilio_payload_and_no_secret_in_error(settings):
    settings.MESSAGING.update(TWILIO_ACCOUNT_SID="AC1", TWILIO_AUTH_TOKEN="segredo", TWILIO_FROM="MG123")
    msg = Message(to="+5561999999999", body="oi", kind="promo")
    with mock.patch("apps.messaging.backends.httpx.post", return_value=_ok()) as post:
        TwilioSmsSender().send(msg)
    assert post.call_args.kwargs["data"] == {"To": "+5561999999999", "Body": "oi", "MessagingServiceSid": "MG123"}
    with mock.patch("apps.messaging.backends.httpx.post", return_value=httpx.Response(401, text="bad", request=httpx.Request("POST", "https://x"))):
        with pytest.raises(RuntimeError) as err:
            TwilioSmsSender().send(msg)
    assert "segredo" not in str(err.value) and "401" in str(err.value)


def test_brevo_sms_marketing_type(settings):
    settings.MESSAGING.update(BREVO_API_KEY="k", BREVO_SMS_SENDER="WTX")
    with mock.patch("apps.messaging.backends.httpx.post", return_value=_ok()) as post:
        BrevoSmsSender().send(Message(to="+5561999999999", body="oi", kind="promo"))
    assert post.call_args.kwargs["json"]["type"] == "marketing" and post.call_args.kwargs["json"]["recipient"] == "5561999999999"


def test_brevo_email_backend_sends_html_and_unsubscribe_headers(settings):
    from django.core.mail import EmailMultiAlternatives

    from apps.core.email_backends import BrevoEmailBackend

    settings.BREVO_API_KEY = "k"
    mail_ = EmailMultiAlternatives("Assunto", "texto", "Alfa via WTX <no-reply@wtx.com>", ["a@x.com"], headers={"List-Unsubscribe": "<https://u>"})
    mail_.attach_alternative("<p>oi</p>", "text/html")
    with mock.patch("apps.core.email_backends.httpx.post", return_value=_ok()) as post:
        assert BrevoEmailBackend().send_messages([mail_]) == 1
    payload = post.call_args.kwargs["json"]
    assert payload["htmlContent"] == "<p>oi</p>" and payload["headers"]["List-Unsubscribe"] == "<https://u>"
    assert payload["textContent"] == "texto"
