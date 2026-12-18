import re

from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework.exceptions import ValidationError

from apps.core.audit import log_action
from apps.core.permissions import min_role, plan_feature, require_verified_email

from .content import GenerationUnavailable, default_content, generate_with_ai
from .models import Site, SiteTemplate
from .render import render_site
from .schema import SECTION_SPECS, clean_accent, clean_content, clean_subdomain, spec_for_ui, text

PERMISSIONS = [min_role("manager"), plan_feature("sites")]


def get_site(company):
    site = Site.objects.filter(company=company).first()
    if site is None:
        site, _ = Site.objects.get_or_create(company=company, defaults={"draft": default_content(company.name)})
    return site


def public_url(site):
    if not site.subdomain:
        return ""
    base = getattr(settings, "SITES_BASE_DOMAIN", "")
    if base:
        return settings.SITES_PUBLIC_URL_TEMPLATE.format(sub=site.subdomain, base=base)
    if getattr(settings, "SITES_PATH_ROUTES", False):
        return f"/s/{site.subdomain}/"
    return ""


def payload(site):
    return {
        "subdomain": site.subdomain or "",
        "template": site.template,
        "accent": site.accent,
        "draft": site.draft,
        "is_published": site.is_published,
        "published_at": site.published_at,
        "has_unpublished_changes": site.has_unpublished_changes,
        "public_url": public_url(site),
        "base_domain": getattr(settings, "SITES_BASE_DOMAIN", ""),
        "can_publish": bool(getattr(settings, "SITES_BASE_DOMAIN", "") or getattr(settings, "SITES_PATH_ROUTES", False)),
        "templates": [{"value": v, "label": l} for v, l in SiteTemplate.choices],
        "spec": spec_for_ui(),
        "section_order": list(SECTION_SPECS.keys()),
    }


class SiteView(APIView):
    permission_classes = PERMISSIONS

    def get(self, request):
        return Response(payload(get_site(request.user.company)))

    def put(self, request):
        site = get_site(request.user.company)
        data = request.data
        if not isinstance(data, dict):
            raise ValidationError("Corpo inválido.")
        if "draft" in data:
            site.draft = clean_content(data["draft"])
        if "template" in data:
            if data["template"] not in SiteTemplate.values:
                raise ValidationError({"template": "Modelo inválido."})
            site.template = data["template"]
        if "accent" in data:
            site.accent = clean_accent(data["accent"])
        if "subdomain" in data:
            value = data["subdomain"]
            if value in (None, ""):
                if site.is_published:
                    raise ValidationError({"subdomain": "Despublique o site antes de remover o endereço."})
                site.subdomain = None
            else:
                site.subdomain = clean_subdomain(value, exclude_site_id=site.pk)
        site.save()
        return Response(payload(site))


class SubdomainCheckView(APIView):
    permission_classes = PERMISSIONS

    def get(self, request):
        site = get_site(request.user.company)
        try:
            value = clean_subdomain(request.query_params.get("value", ""), exclude_site_id=site.pk)
        except ValidationError as exc:
            return Response({"available": False, "message": str(exc.detail[0])})
        return Response({"available": True, "message": "Endereço disponível.", "value": value})


class PreviewView(APIView):
    """HTML do rascunho para o editor mostrar num quadro isolado. Aceita um rascunho ainda não salvo."""

    permission_classes = PERMISSIONS

    def post(self, request):
        site = get_site(request.user.company)
        data = request.data if isinstance(request.data, dict) else {}
        draft = clean_content(data["draft"]) if "draft" in data else site.draft
        template = data.get("template", site.template)
        template = template if template in SiteTemplate.values else site.template
        accent = clean_accent(data["accent"]) if "accent" in data else site.accent
        return Response({"html": render_site(draft, template, accent, form_action="#", preview=True)})


class GenerateView(APIView):
    permission_classes = PERMISSIONS
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    def post(self, request):
        site = get_site(request.user.company)
        data = request.data if isinstance(request.data, dict) else {}
        mode = data.get("mode", "ai")
        if mode not in ("ai", "template"):
            raise ValidationError({"mode": "Use 'ai' ou 'template'."})
        if mode == "ai":
            require_verified_email(request.user)  # o modelo pronto continua liberado; só a IA (que gasta tokens) espera a confirmação
        description = text(data.get("description"), 1500, "Descrição")
        business = dict((site.draft or {}).get("business") or {})
        business.setdefault("name", request.user.company.name)
        business["name"] = business["name"] or request.user.company.name

        generated_with, notice = "template", ""
        content = None
        if mode == "ai":
            try:
                content = generate_with_ai(request.user.company, request.user, description, business)
                generated_with = "ai"
            except GenerationUnavailable as exc:
                notice = f"Não consegui usar a IA agora ({exc}) Usei o modelo pronto, que você pode editar."
        if content is None:
            content = default_content(business["name"], description, business)
        site.draft = content
        site.save(update_fields=["draft", "updated_at"])
        log_action("site.generated", request=request, target=site, mode=generated_with)
        return Response({**payload(site), "generated_with": generated_with, "notice": notice})


def _plain_text(raw, limit=6000):
    """Tira scripts, estilos e marcações de um HTML colado do chat e devolve só o texto, para a IA reaproveitar."""
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", raw).strip()[:limit]


class FromChatView(APIView):
    """Cria o rascunho do Meu site a partir de uma resposta do chat de IA. Nunca publica nada: o dono revisa antes."""

    permission_classes = PERMISSIONS
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    def post(self, request):
        require_verified_email(request.user)
        data = request.data if isinstance(request.data, dict) else {}
        raw = data.get("content")
        if not isinstance(raw, str) or len(raw.strip()) < 20:
            raise ValidationError({"content": "Não há conteúdo para criar o site."})
        description = _plain_text(raw[:60000])
        site = get_site(request.user.company)
        business = dict((site.draft or {}).get("business") or {})
        business["name"] = business.get("name") or request.user.company.name
        generated_with, notice = "template", ""
        try:
            content = generate_with_ai(request.user.company, request.user, description, business)
            generated_with = "ai"
        except GenerationUnavailable as exc:
            content = default_content(business["name"], description[:1500], business)
            notice = f"Não consegui usar a IA agora ({exc}) Usei o modelo pronto, que você pode editar."
        site.draft = content
        site.save(update_fields=["draft", "updated_at"])
        log_action("site.generated_from_chat", request=request, target=site, mode=generated_with)
        return Response({**payload(site), "generated_with": generated_with, "notice": notice})


class PublishView(APIView):
    permission_classes = PERMISSIONS

    def post(self, request):
        site = get_site(request.user.company)
        if not payload(site)["can_publish"]:
            raise ValidationError("A publicação de sites ainda não está configurada neste servidor (SITES_BASE_DOMAIN).")
        if not site.subdomain:
            raise ValidationError({"subdomain": "Escolha o endereço do site antes de publicar."})
        content = clean_content(site.draft)
        if not any(s["type"] == "hero" for s in content["sections"]) or not content["business"]["name"]:
            raise ValidationError("Inclua o nome da empresa e uma seção de destaque antes de publicar.")
        site.draft = content
        site.publish()
        log_action("site.published", request=request, target=site, subdomain=site.subdomain)
        return Response(payload(site))


class UnpublishView(APIView):
    permission_classes = PERMISSIONS

    def post(self, request):
        site = get_site(request.user.company)
        site.unpublish()
        log_action("site.unpublished", request=request, target=site, subdomain=site.subdomain)
        return Response(payload(site), status=status.HTTP_200_OK)
