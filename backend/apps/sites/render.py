"""Monta o HTML do site a partir do conteúdo validado. Os textos passam pelo autoescape do Django."""
from django.template.loader import render_to_string

from .schema import HEX_COLOR, SECTION_LABELS, phone_digits

THEMES = {
    "clean": {"bg": "#FFFFFF", "surface": "#F4F6F9", "text": "#141922", "muted": "#566070", "line": "#E1E6ED", "font": "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif", "display": "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif", "hero_align": "left"},
    "noir": {"bg": "#0C0F14", "surface": "#151B24", "text": "#EDF0F5", "muted": "#9AA4B5", "line": "#273043", "font": "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif", "display": "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif", "hero_align": "left"},
    "classic": {"bg": "#FBF8F3", "surface": "#F1EBE1", "text": "#2A2621", "muted": "#6B635A", "line": "#E2D9CB", "font": "Georgia, 'Times New Roman', serif", "display": "Georgia, 'Times New Roman', serif", "hero_align": "center"},
}


def _contrast_text(hex_color):
    """Texto preto ou branco sobre a cor de destaque, conforme a luminância (WCAG)."""
    r, g, b = (int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    luminance = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    return "#0B0E14" if luminance > 0.4 else "#FFFFFF"


def _links(business):
    whatsapp, phone = phone_digits(business.get("whatsapp")), phone_digits(business.get("phone"))
    return {
        "whatsapp": f"https://wa.me/{whatsapp}" if whatsapp else "",
        "phone": f"tel:+{phone}" if phone else "",
        "email": f"mailto:{business['email']}" if business.get("email") else "",
    }


def render_site(content, template, accent, *, form_action="", preview=False, sent=False, error=""):
    if not HEX_COLOR.match(accent or ""):
        accent = "#2F6BFF"
    business = content.get("business", {})
    sections = content.get("sections", [])
    links = _links(business)
    has_contact = any(s["type"] == "contact" for s in sections)

    prepared = []
    for section in sections:
        item = dict(section)
        if section["type"] == "hero":
            target = section.get("cta_target", "contact")
            href = "#contato" if target == "contact" and has_contact else links.get(target, "")
            if not href and has_contact:
                href = "#contato"
            item["cta_href"] = href
        prepared.append(item)

    nav = [{"id": s["id"] if s["type"] != "contact" else "contato", "label": s.get("title") or SECTION_LABELS[s["type"]]} for s in sections if s["type"] != "hero"]
    theme = THEMES.get(template, THEMES["clean"])
    description = next((s.get("subheadline") for s in sections if s["type"] == "hero" and s.get("subheadline")), "") or business.get("tagline", "")
    return render_to_string(
        "sites/site.html",
        {
            "business": business,
            "sections": prepared,
            "nav": nav,
            "links": links,
            "theme": theme,
            "template": template,
            "accent": accent,
            "accent_text": _contrast_text(accent),
            "form_action": form_action,
            "preview": preview,
            "sent": sent,
            "error": error,
            "description": description[:160],
        },
    )
