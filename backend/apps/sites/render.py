"""Monta o HTML do site a partir do conteúdo validado. Os textos passam pelo autoescape do Django."""
from django.template.loader import render_to_string

from .schema import HEX_COLOR, SECTION_LABELS, phone_digits

# Pilhas de fontes do sistema: o site público não carrega nada de fora (a CSP bloqueia), então a personalidade vem
# de escolher bem a pilha de cada modelo. Cada modelo é um material com traço próprio, não só outras cores.
_SANS = "'Avenir Next', 'Segoe UI Variable Text', 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
_SANS_DISPLAY = "'Avenir Next', 'Segoe UI Variable Display', 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
_SERIF = "Charter, 'Bitstream Charter', 'Iowan Old Style', 'Palatino Linotype', Palatino, Georgia, serif"
_HUMANIST = "Optima, Candara, 'Gill Sans', 'Trebuchet MS', 'Segoe UI', sans-serif"

# hero: "plain" (só texto), "split" (texto + ficha com os dados reais do negócio) ou "block" (faixa na cor de destaque).
# services: "rows" (lista com filetes) ou "cards" (cartões). Nenhuma cor fica fora daqui: a página só usa estes tokens.
THEMES = {
    "clean": {"bg": "#FCFCFB", "surface": "#F2F3F1", "text": "#16191D", "muted": "#555B63", "line": "#E0E2DF", "font": _SANS, "display": _SANS_DISPLAY, "hero": "split", "services": "rows", "radius": 10, "weight": 650,
              "err_bg": "#FBEAE8", "err_text": "#7A1A12", "err_line": "#E2A39C"},
    "noir": {"bg": "#0D1015", "surface": "#161B22", "text": "#ECEFF4", "muted": "#9BA4B3", "line": "#272F3B", "font": _SANS, "display": _SANS_DISPLAY, "hero": "plain", "services": "rows", "radius": 12, "weight": 650,
             "err_bg": "#2A1517", "err_text": "#F4B9B4", "err_line": "#6B2B2E"},
    "classic": {"bg": "#FAF6EF", "surface": "#F0E9DC", "text": "#27231E", "muted": "#675F54", "line": "#DED4C3", "font": _SERIF, "display": _SERIF, "hero": "plain", "services": "rows", "radius": 4, "weight": 600,
                "err_bg": "#F8E6E1", "err_text": "#7A1F14", "err_line": "#DDA79E"},
    "bold": {"bg": "#FDFDFC", "surface": "#F3F4F6", "text": "#101114", "muted": "#4F5560", "line": "#DEE1E6", "font": _SANS, "display": _SANS_DISPLAY, "hero": "block", "services": "cards", "radius": 16, "weight": 800,
             "err_bg": "#FBE9E7", "err_text": "#7A1A12", "err_line": "#E2A39C"},
    "atelier": {"bg": "#F7F4EE", "surface": "#EDE8DE", "text": "#1F2421", "muted": "#5E6760", "line": "#D9D3C5", "font": _HUMANIST, "display": _SERIF, "hero": "split", "services": "cards", "radius": 2, "weight": 600,
                "err_bg": "#F6E4DF", "err_text": "#7A1F14", "err_line": "#DCA89F"},
}


def _luminance(hex_color):
    r, g, b = (int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


_INK, _PAPER = "#0E1116", "#FBFAF7"  # nem preto nem branco puros


def _ratio(fg, bg):
    hi, lo = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _contrast_text(hex_color):
    """Texto sobre a cor de destaque: a opção de maior contraste (WCAG). Prefere tinta/papel levemente tingidos;
    só cai para preto/branco puros quando os tingidos não chegam a 4.5:1 e os puros chegam."""
    best = max((_INK, _PAPER), key=lambda c: _ratio(c, hex_color))
    if _ratio(best, hex_color) >= 4.5:
        return best
    pure = max(("#000000", "#FFFFFF"), key=lambda c: _ratio(c, hex_color))
    return pure if _ratio(pure, hex_color) > _ratio(best, hex_color) else best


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
    facts = [(label, business.get(key, "")) for key, label in (("hours", "Horário"), ("address", "Endereço"), ("whatsapp", "WhatsApp")) if business.get(key)] if theme["hero"] == "split" else []
    description = next((s.get("subheadline") for s in sections if s["type"] == "hero" and s.get("subheadline")), "") or business.get("tagline", "")
    return render_to_string(
        "sites/site.html",
        {
            "business": business,
            "sections": prepared,
            "nav": nav,
            "links": links,
            "facts": facts,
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
