"""Esquema do conteúdo do site. Tudo que o cliente (ou a IA) escreve passa por aqui antes de ser salvo.

Princípios: só texto puro (nada de HTML nem URLs livres), limites de tamanho e campos desconhecidos descartados.
Os links dos botões são montados pelo servidor a partir de um destino fixo (contato, WhatsApp ou telefone).
"""
import re
import uuid

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from rest_framework.exceptions import ValidationError

MAX_SECTIONS = 12
CTA_TARGETS = ("contact", "whatsapp", "phone")
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
SECTION_ID = re.compile(r"^[a-z0-9-]{1,24}$")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

SECTION_LABELS = {
    "hero": "Destaque",
    "about": "Sobre",
    "services": "Serviços",
    "benefits": "Diferenciais",
    "testimonials": "Depoimentos",
    "faq": "Perguntas frequentes",
    "contact": "Contato",
}

BUSINESS_FIELDS = {"name": 120, "tagline": 160, "phone": 30, "whatsapp": 30, "email": 120, "address": 200, "hours": 200}

FIELD_LABELS = {
    "headline": "Título principal", "subheadline": "Frase de apoio", "cta_label": "Texto do botão", "title": "Título da seção",
    "text": "Texto", "name": "Nome", "description": "Descrição", "price": "Preço (opcional)", "question": "Pergunta", "answer": "Resposta",
}
ITEM_LABELS = {"services": "Serviço", "benefits": "Diferencial", "testimonials": "Depoimento", "faq": "Pergunta"}


def spec_for_ui():
    """Descrição do esquema para o editor: o formulário é gerado a partir dela, então os limites nunca ficam desencontrados."""
    out = {}
    for kind, (fields, list_spec) in SECTION_SPECS.items():
        entry = {"label": SECTION_LABELS[kind], "fields": [{"key": k, "label": FIELD_LABELS.get(k, k), "max": m, "long": k in ("text", "subheadline", "description", "answer")} for k, m in fields.items()]}
        if list_spec:
            key, item_fields, max_items = list_spec
            entry["list"] = {"key": key, "item_label": ITEM_LABELS[kind], "max": max_items, "fields": [{"key": k, "label": FIELD_LABELS.get(k, k), "max": m, "long": k in ("text", "description", "answer")} for k, m in item_fields.items()]}
        out[kind] = entry
    return out


# tipo -> (campos de texto {nome: limite}, campo de lista (nome, {campo: limite}, máx. itens) ou None)
SECTION_SPECS = {
    "hero": ({"headline": 140, "subheadline": 300, "cta_label": 40}, None),
    "about": ({"title": 100, "text": 1500}, None),
    "services": ({"title": 100}, ("items", {"name": 80, "description": 300, "price": 40}, 12)),
    "benefits": ({"title": 100}, ("items", {"title": 80, "text": 300}, 8)),
    "testimonials": ({"title": 100}, ("items", {"name": 80, "text": 400}, 6)),
    "faq": ({"title": 100}, ("items", {"question": 160, "answer": 600}, 10)),
    "contact": ({"title": 100, "text": 400}, None),
}


def text(value, limit, label, lenient=False):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError(f"{label}: informe um texto.")
    value = _CONTROL.sub("", value).replace("\r\n", "\n").strip()
    if len(value) > limit:
        if lenient:
            return value[:limit].rstrip()
        raise ValidationError(f"{label}: use no máximo {limit} caracteres (tem {len(value)}).")
    return value


def phone_digits(value):
    return re.sub(r"\D", "", value or "")


def _clean_business(raw):
    if not isinstance(raw, dict):
        raise ValidationError("Dados da empresa inválidos.")
    out = {key: text(raw.get(key), limit, f"Empresa, {key}") for key, limit in BUSINESS_FIELDS.items()}
    if out["email"]:
        try:
            validate_email(out["email"])
        except DjangoValidationError:
            raise ValidationError("Empresa, e-mail: informe um e-mail válido.")
    for key in ("phone", "whatsapp"):
        digits = phone_digits(out[key])
        if out[key] and not 8 <= len(digits) <= 15:
            raise ValidationError(f"Empresa, {key}: informe um número com DDD.")
    return out


def _clean_section(raw, index, lenient=False):
    if not isinstance(raw, dict):
        raise ValidationError(f"Seção {index + 1}: formato inválido.")
    kind = raw.get("type")
    if kind not in SECTION_SPECS:
        raise ValidationError(f"Seção {index + 1}: tipo desconhecido.")
    fields, list_spec = SECTION_SPECS[kind]
    label = SECTION_LABELS[kind]
    section_id = raw.get("id")
    if not isinstance(section_id, str) or not SECTION_ID.match(section_id):
        section_id = f"{kind}-{uuid.uuid4().hex[:6]}"
    out = {"id": section_id, "type": kind}
    for name, limit in fields.items():
        out[name] = text(raw.get(name), limit, f"{label}, {name}", lenient)
    if kind == "hero":
        target = raw.get("cta_target", "contact")
        out["cta_target"] = target if target in CTA_TARGETS else "contact"
    if kind == "contact":
        out["show_form"] = bool(raw.get("show_form", True))
    if list_spec:
        key, item_fields, max_items = list_spec
        items = raw.get(key) or []
        if not isinstance(items, list):
            raise ValidationError(f"{label}: a lista é inválida.")
        if len(items) > max_items and lenient:
            items = items[:max_items]
        if len(items) > max_items:
            raise ValidationError(f"{label}: no máximo {max_items} itens.")
        cleaned = []
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                raise ValidationError(f"{label}, item {i + 1}: formato inválido.")
            row = {name: text(item.get(name), limit, f"{label}, item {i + 1}, {name}", lenient) for name, limit in item_fields.items()}
            if any(row.values()):  # descarta itens totalmente vazios
                cleaned.append(row)
        out[key] = cleaned
    return out


def clean_content(raw, lenient=False):
    """Valida e normaliza o conteúdo. Levanta ValidationError (DRF) com mensagem em português."""
    if not isinstance(raw, dict):
        raise ValidationError("Conteúdo do site inválido.")
    sections_raw = raw.get("sections", [])
    if not isinstance(sections_raw, list):
        raise ValidationError("As seções do site são inválidas.")
    if len(sections_raw) > MAX_SECTIONS and lenient:
        sections_raw = sections_raw[:MAX_SECTIONS]
    if len(sections_raw) > MAX_SECTIONS:
        raise ValidationError(f"Use no máximo {MAX_SECTIONS} seções.")
    sections, seen = [], set()
    for index, item in enumerate(sections_raw):
        section = _clean_section(item, index, lenient)
        while section["id"] in seen:
            section["id"] = f"{section['type']}-{uuid.uuid4().hex[:6]}"
        seen.add(section["id"])
        sections.append(section)
    return {"business": _clean_business(raw.get("business", {})), "sections": sections}


def clean_accent(value):
    if not isinstance(value, str) or not HEX_COLOR.match(value):
        raise ValidationError("Cor inválida. Use o formato #RRGGBB.")
    return value.upper()


# ---- endereço (subdomínio) ----
SUBDOMAIN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,38})[a-z0-9]$")
RESERVED_SUBDOMAINS = {
    "www", "app", "api", "admin", "mail", "email", "smtp", "imap", "ftp", "static", "assets", "cdn", "media",
    "login", "painel", "dashboard", "suporte", "support", "ajuda", "help", "status", "docs", "blog", "wtx",
    "billing", "pagamento", "webhook", "webhooks", "sites", "site", "staging", "dev", "test", "teste", "demo",
    "ns1", "ns2", "mx", "vpn", "secure", "seguro", "conta", "account", "auth", "oauth", "sso",
}


def clean_subdomain(value, *, exclude_site_id=None):
    from .models import Site

    if not isinstance(value, str):
        raise ValidationError("Endereço inválido.")
    value = value.strip().lower()
    if not SUBDOMAIN.match(value) or "--" in value:
        raise ValidationError("Use de 3 a 40 letras minúsculas, números ou hífens, sem começar ou terminar com hífen.")
    if value in RESERVED_SUBDOMAINS:
        raise ValidationError("Este endereço é reservado. Escolha outro.")
    qs = Site.objects.filter(subdomain=value)
    if exclude_site_id:
        qs = qs.exclude(pk=exclude_site_id)
    if qs.exists():
        raise ValidationError("Este endereço já está em uso. Escolha outro.")
    return value
