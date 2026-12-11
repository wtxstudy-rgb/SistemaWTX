"""Atendimento público do site de cada cliente: a página, o robots.txt e o formulário de contato (vira lead no CRM)."""
import re
from datetime import date
from urllib.parse import urlparse

from django.core.cache import cache
from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse, HttpResponseNotAllowed
from rest_framework.exceptions import ValidationError

from apps.core.audit import client_ip

from .models import Site
from .render import render_site
from .schema import text

CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
LEADS_PER_IP_HOUR = 5
LEADS_PER_SITE_DAY = 100


def site_feature_enabled(company):
    subscription = getattr(company, "subscription", None)
    return bool(subscription and subscription.is_valid and subscription.plan.features.get("sites"))


def find_published(subdomain):
    site = Site.objects.filter(subdomain=subdomain, is_published=True, company__is_active=True).select_related("company").first()
    if site and site_feature_enabled(site.company) and site.published:
        return site
    return None


def _harden(response, *, cache_seconds=60):
    response["Content-Security-Policy"] = CSP
    response["X-Content-Type-Options"] = "nosniff"
    response["X-Frame-Options"] = "DENY"
    response["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
    response["Cache-Control"] = f"public, max-age={cache_seconds}" if cache_seconds else "no-store"
    return response


def not_found():
    body = "<!doctype html><html lang='pt-BR'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Site não encontrado</title><body style='font:17px/1.6 system-ui;max-width:32rem;margin:15vh auto;padding:0 24px'><h1 style='font-size:24px'>Site não encontrado</h1><p>Este endereço não está publicado. Confira se digitou certo.</p></body></html>"
    return _harden(HttpResponse(body, status=404, content_type="text/html; charset=utf-8"), cache_seconds=0)


def _page(site, *, form_action, sent=False, error="", status=200):
    html = render_site(site.published, site.published_template or site.template, site.published_accent or site.accent, form_action=form_action, sent=sent, error=error)
    return _harden(HttpResponse(html, status=status, content_type="text/html; charset=utf-8"), cache_seconds=0 if (sent or error) else 60)


def _redirect(url):
    response = HttpResponse(status=303)
    response["Location"] = url
    return _harden(response, cache_seconds=0)


def _throttled(site, request):
    ip = client_ip(request) or "unknown"
    day_key = f"site-leads-day:{site.pk}:{date.today().isoformat()}"
    ip_key = f"site-leads-ip:{site.pk}:{ip}"
    cache.add(day_key, 0, 86400)
    cache.add(ip_key, 0, 3600)
    if cache.incr(day_key) > LEADS_PER_SITE_DAY or cache.incr(ip_key) > LEADS_PER_IP_HOUR:
        return True
    return False


def _first_message(exc):
    detail = exc.detail
    if isinstance(detail, (list, tuple)) and detail:
        detail = detail[0]
    return str(detail)


def create_lead(site, *, name, email, phone, message):
    from apps.crm.models import Contact, Interaction, InteractionType, Kind, Origin, Stage

    company = site.company
    existing = None
    if email:
        existing = Contact.objects.for_company(company).filter(email__iexact=email).first()
    if existing is None and phone:
        existing = Contact.objects.for_company(company).filter(phone=phone).first()
    note = f"Mensagem enviada pelo site: {message}" if message else "Pediu contato pelo site."
    if existing:
        Interaction.objects.create(company=company, contact=existing, type=InteractionType.NOTE, content=note)
        return existing, False
    contact = Contact.objects.create(
        company=company, name=name, email=email, phone=phone, kind=Kind.LEAD, origin=Origin.WEBSITE, stage=Stage.NEW,
        notes=f"Via site ({site.subdomain}). {message}".strip(),
    )
    return contact, True


def handle_contact(request, site, *, home_url, form_action):
    origin = request.headers.get("Origin")
    if origin and urlparse(origin).netloc.lower() != request.get_host().lower():
        return _harden(HttpResponse("Origem não permitida.", status=403, content_type="text/plain; charset=utf-8"), cache_seconds=0)
    data = request.POST
    if data.get("website"):  # armadilha para robôs: finge sucesso e não grava nada
        return _redirect(f"{home_url}?enviado=1#contato")
    if _throttled(site, request):
        return _page(site, form_action=form_action, error="Muitas mensagens em pouco tempo. Tente novamente mais tarde.", status=429)
    try:
        name = text(data.get("name"), 120, "Nome")
        email = text(data.get("email"), 120, "E-mail")
        phone = text(data.get("phone"), 30, "Telefone")
        message = text(data.get("message"), 1000, "Mensagem")
        if not name:
            raise ValidationError("Informe seu nome.")
        if not email and not phone:
            raise ValidationError("Informe um telefone ou e-mail para retornarmos.")
        if email:
            try:
                validate_email(email)
            except DjangoValidationError:
                raise ValidationError("Informe um e-mail válido.")
        if phone and not 8 <= len(re.sub(r"\D", "", phone)) <= 15:
            raise ValidationError("Informe o telefone com DDD.")
    except ValidationError as exc:
        return _page(site, form_action=form_action, error=_first_message(exc), status=400)
    create_lead(site, name=name, email=email, phone=phone, message=message)
    return _redirect(f"{home_url}?enviado=1#contato")


def serve(request, subdomain, *, path, home_url, form_action):
    """Despacha a requisição pública de um site. `path` é o caminho dentro do site ('/', '/contato', '/robots.txt')."""
    site = find_published(subdomain)
    if site is None:
        return not_found()
    if path == "/robots.txt":
        return _harden(HttpResponse("User-agent: *\nAllow: /\n", content_type="text/plain; charset=utf-8"))
    if path == "/contato":
        if request.method != "POST":
            return _redirect(f"{home_url}#contato")
        return handle_contact(request, site, home_url=home_url, form_action=form_action)
    if path != "/":
        return not_found()
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])
    return _page(site, form_action=form_action, sent=request.GET.get("enviado") == "1")
