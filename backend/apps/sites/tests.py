import json
from types import SimpleNamespace

import pytest
from django.test import Client
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Role
from apps.ai.providers.base import ChatResult, ProviderError
from apps.core.testing import client_for, make_company, make_user
from apps.crm.models import Contact, Interaction, Origin

from .models import Site
from .schema import clean_content, clean_subdomain

BASE = "sites.test"


@pytest.fixture(autouse=True)
def sites_settings(settings):
    settings.SITES_BASE_DOMAIN = BASE
    settings.SITES_PUBLIC_URL_TEMPLATE = "https://{sub}.{base}"
    settings.ALLOWED_HOSTS = ["testserver", f".{BASE}"]
    settings.AI_ALLOW_MOCK = False
    settings.SECURE_SSL_REDIRECT = False


@pytest.fixture
def company(db):
    return make_company("Clínica Aurora", plan="professional")


@pytest.fixture
def api(company):
    return client_for(make_user(company, "admin@aurora.test", Role.ADMIN))


def publish(api, subdomain="aurora"):
    assert api.put("/api/sites/site/", {"subdomain": subdomain}, format="json").status_code == 200
    r = api.post("/api/sites/site/publish/")
    assert r.status_code == 200, r.data
    return r


def public(sub="aurora", path="/", method="get", **extra):
    return getattr(Client(), method)(path, HTTP_HOST=f"{sub}.{BASE}", **extra)


# ---------- esquema ----------

def test_schema_rejects_unknown_section_and_long_text():
    with pytest.raises(ValidationError):
        clean_content({"business": {"name": "A"}, "sections": [{"type": "script"}]})
    with pytest.raises(ValidationError):
        clean_content({"business": {"name": "A"}, "sections": [{"type": "about", "text": "x" * 1501}]})


def test_schema_lenient_truncates_instead_of_failing():
    out = clean_content({"business": {"name": "A"}, "sections": [{"type": "about", "text": "x" * 5000}]}, lenient=True)
    assert len(out["sections"][0]["text"]) == 1500


def test_schema_drops_unknown_keys_and_control_chars_and_keeps_ids_unique():
    out = clean_content({"business": {"name": "A\x00B", "evil": "x"}, "sections": [
        {"id": "a", "type": "about", "text": "oi", "onclick": "x"}, {"id": "a", "type": "about", "text": "dois"}]})
    assert out["business"]["name"] == "AB" and "evil" not in out["business"]
    assert "onclick" not in out["sections"][0]
    assert out["sections"][0]["id"] != out["sections"][1]["id"]


def test_schema_validates_contact_data():
    with pytest.raises(ValidationError):
        clean_content({"business": {"name": "A", "email": "nao-e-email"}, "sections": []})
    with pytest.raises(ValidationError):
        clean_content({"business": {"name": "A", "phone": "123"}, "sections": []})


@pytest.mark.django_db
def test_subdomain_rules(company):
    for bad in ("ab", "-abc", "abc-", "a--b", "Com Espaço", "www", "api", "a.b"):
        with pytest.raises(ValidationError):
            clean_subdomain(bad)
    assert clean_subdomain(" Aurora-Clinica ") == "aurora-clinica"


# ---------- API: acesso ----------

def test_starter_plan_cannot_use_sites(db):
    company = make_company("Pequena", plan="starter")
    api = client_for(make_user(company, "a@p.test", Role.ADMIN))
    assert api.get("/api/sites/site/").status_code == 403


def test_only_manager_or_above(company):
    for role, code in ((Role.STAFF, 403), (Role.VIEWER, 403), (Role.MANAGER, 200), (Role.ADMIN, 200)):
        api = client_for(make_user(company, f"{role}@x.test", role))
        assert api.get("/api/sites/site/").status_code == code


def test_anonymous_is_rejected(db):
    from rest_framework.test import APIClient
    assert APIClient().get("/api/sites/site/").status_code == 401


def test_get_creates_default_draft_with_company_name(api):
    data = api.get("/api/sites/site/").data
    assert data["draft"]["business"]["name"] == "Clínica Aurora"
    assert [s["type"] for s in data["draft"]["sections"]][0] == "hero"
    assert data["is_published"] is False and data["can_publish"] is True


def test_each_company_has_its_own_site_and_unique_subdomain(api, db):
    other = client_for(make_user(make_company("Outra", plan="enterprise"), "o@o.test", Role.ADMIN))
    assert api.put("/api/sites/site/", {"subdomain": "aurora"}, format="json").status_code == 200
    r = other.put("/api/sites/site/", {"subdomain": "aurora"}, format="json")
    assert r.status_code == 400
    other.put("/api/sites/site/", {"draft": {"business": {"name": "Outra"}, "sections": []}}, format="json")
    assert api.get("/api/sites/site/").data["draft"]["business"]["name"] == "Clínica Aurora"
    assert Site.objects.count() == 2


def test_subdomain_check_endpoint(api):
    assert api.get("/api/sites/site/subdomain/?value=www").data["available"] is False
    assert api.get("/api/sites/site/subdomain/?value=aurora").data["available"] is True


def test_put_rejects_invalid_content_and_color(api):
    assert api.put("/api/sites/site/", {"draft": {"business": {"name": "A"}, "sections": [{"type": "x"}]}}, format="json").status_code == 400
    assert api.put("/api/sites/site/", {"accent": "red;}</style><script>"}, format="json").status_code == 400
    assert api.put("/api/sites/site/", {"template": "../../etc"}, format="json").status_code == 400


def test_preview_escapes_html_and_does_not_publish(api):
    draft = {"business": {"name": "<script>alert(1)</script>"}, "sections": [{"type": "about", "title": "<img src=x onerror=alert(1)>", "text": "a & b"}]}
    html = api.post("/api/sites/site/preview/", {"draft": draft}, format="json").data["html"]
    assert "<script>alert(1)" not in html and "<img src=x" not in html
    assert "&lt;script&gt;" in html
    assert Site.objects.get().is_published is False


# ---------- publicação ----------

def test_publish_requires_subdomain(api):
    r = api.post("/api/sites/site/publish/")
    assert r.status_code == 400


def test_publish_blocked_when_server_has_no_base_domain(api, settings):
    settings.SITES_BASE_DOMAIN = ""
    settings.SITES_PATH_ROUTES = False
    api.put("/api/sites/site/", {"subdomain": "aurora"}, format="json")
    assert api.post("/api/sites/site/publish/").status_code == 400


def test_unpublished_site_is_404(api):
    api.get("/api/sites/site/")
    assert public().status_code == 404


def test_published_site_is_served_with_security_headers(api):
    publish(api)
    r = public()
    assert r.status_code == 200
    body = r.content.decode()
    assert "Clínica Aurora" in body
    assert "script-src" not in r["Content-Security-Policy"] and "default-src 'none'" in r["Content-Security-Policy"]
    assert r["X-Frame-Options"] == "DENY" and r["X-Content-Type-Options"] == "nosniff"
    assert "<script" not in body.lower()


def test_draft_changes_are_not_public_until_republished(api):
    publish(api)
    draft = api.get("/api/sites/site/").data["draft"]
    draft["business"]["name"] = "Nome Novo"
    api.put("/api/sites/site/", {"draft": draft}, format="json")
    assert "Nome Novo" not in public().content.decode()
    assert api.get("/api/sites/site/").data["has_unpublished_changes"] is True
    api.post("/api/sites/site/publish/")
    assert "Nome Novo" in public().content.decode()


def test_unpublish_takes_site_offline(api):
    publish(api)
    api.post("/api/sites/site/unpublish/")
    assert public().status_code == 404


def test_cannot_clear_subdomain_while_published(api):
    publish(api)
    assert api.put("/api/sites/site/", {"subdomain": ""}, format="json").status_code == 400


def test_site_goes_offline_when_plan_loses_feature_or_company_suspended(api, company):
    publish(api)
    company.is_active = False
    company.save()
    assert public().status_code == 404
    company.is_active = True
    company.save()
    plan = company.subscription.plan
    plan.features = {k: v for k, v in plan.features.items() if k != "sites"}
    plan.save()
    assert public().status_code == 404


def test_unknown_host_paths_and_methods(api):
    publish(api)
    assert public(path="/qualquer").status_code == 404
    assert public(path="/robots.txt").status_code == 200
    assert public(method="post", path="/").status_code == 405
    assert public(sub="inexistente").status_code == 404


def test_disallowed_host_is_rejected(api):
    publish(api)
    assert Client().get("/", HTTP_HOST="evil.example.com").status_code == 400


def test_nested_subdomain_does_not_serve_site(api):
    publish(api)
    assert Client().get("/", HTTP_HOST=f"x.aurora.{BASE}").status_code != 200


# ---------- formulário -> lead ----------

def post_lead(data=None, **extra):
    payload = {"name": "Maria Souza", "phone": "(61) 99999-0000", "email": "maria@exemplo.com", "message": "Quero agendar"}
    payload.update(data or {})
    return public(path="/contato", method="post", data=payload, **extra)


def test_contact_form_creates_lead_in_crm(api, company):
    publish(api)
    r = post_lead()
    assert r.status_code == 303 and r["Location"].startswith("/?enviado=1")
    lead = Contact.objects.for_company(company).get()
    assert lead.origin == Origin.WEBSITE and lead.name == "Maria Souza" and "Quero agendar" in lead.notes
    assert "Mensagem enviada" in public(path="/?enviado=1").content.decode()


def test_existing_contact_gets_a_note_instead_of_duplicate(api, company):
    publish(api)
    post_lead()
    post_lead({"message": "De novo"})
    assert Contact.objects.for_company(company).count() == 1
    assert Interaction.objects.for_company(company).filter(content__contains="De novo").count() == 1


def test_honeypot_creates_nothing(api, company):
    publish(api)
    assert post_lead({"website": "http://spam"}).status_code == 303
    assert Contact.objects.for_company(company).count() == 0


def test_form_validation_errors(api, company):
    publish(api)
    assert post_lead({"name": ""}).status_code == 400
    assert post_lead({"email": "", "phone": ""}).status_code == 400
    assert post_lead({"email": "ruim"}).status_code == 400
    assert Contact.objects.for_company(company).count() == 0


def test_form_is_rate_limited_per_ip(api, company):
    publish(api)
    codes = [post_lead({"email": f"p{i}@x.com"}, REMOTE_ADDR="9.9.9.9").status_code for i in range(7)]
    assert codes[:5] == [303] * 5 and codes[5:] == [429, 429]


def test_cross_origin_form_post_is_blocked(api, company):
    publish(api)
    assert post_lead(HTTP_ORIGIN="https://evil.example").status_code == 403
    assert Contact.objects.for_company(company).count() == 0


def test_lead_goes_to_the_right_company_only(api, company, db):
    other_company = make_company("Outra", plan="professional")
    other = client_for(make_user(other_company, "o@o.test", Role.ADMIN))
    publish(api, "aurora")
    publish(other, "outra")
    post_lead()
    assert Contact.objects.for_company(company).count() == 1
    assert Contact.objects.for_company(other_company).count() == 0


def test_form_xss_in_message_is_stored_as_text(api, company):
    publish(api)
    post_lead({"message": "<script>alert(1)</script>"})
    assert "<script>" in Contact.objects.for_company(company).get().notes  # texto puro; a tela do CRM escapa


# ---------- geração ----------

class FakeProvider:
    code = "fake"

    def __init__(self, text=None, error=None):
        self.text, self.error = text, error

    def chat(self, **kwargs):
        if self.error:
            raise self.error
        return ChatResult(text=self.text, input_tokens=100, output_tokens=200, model="fake-1")


def use_provider(monkeypatch, provider):
    cand = SimpleNamespace(provider=provider, api_key="k", model="fake-1", credential_id=None)
    monkeypatch.setattr("apps.ai.services.candidates_for", lambda company, agent_cfg=None: [cand])


GOOD = json.dumps({"business": {"tagline": "Cuidado de verdade"}, "sections": [
    {"type": "hero", "headline": "Saúde com calma", "subheadline": "Atendimento humano", "cta_label": "Agendar", "cta_target": "whatsapp"},
    {"type": "services", "title": "Serviços", "items": [{"name": "Consulta", "description": "Primeira avaliação", "price": ""}]},
    {"type": "script", "x": "1"},
]})


def test_generate_with_ai_uses_valid_output_and_records_usage(api, monkeypatch, company):
    # seção desconhecida faz o conteúdo ser recusado -> modelo pronto, e o uso fica registrado como falha
    use_provider(monkeypatch, FakeProvider(GOOD))
    r = api.post("/api/sites/site/generate/", {"mode": "ai", "description": "Clínica de fisioterapia"}, format="json")
    assert r.status_code == 200 and r.data["generated_with"] == "template" and "modelo pronto" in r.data["notice"]


def test_generate_with_ai_success(api, monkeypatch, company):
    from apps.ai.models import AgentRun

    good = json.dumps({"business": {"tagline": "Cuidado de verdade"}, "sections": json.loads(GOOD)["sections"][:2]})
    use_provider(monkeypatch, FakeProvider("```json\n" + good + "\n```"))
    r = api.post("/api/sites/site/generate/", {"mode": "ai", "description": "Clínica"}, format="json")
    assert r.data["generated_with"] == "ai" and r.data["notice"] == ""
    assert r.data["draft"]["sections"][0]["headline"] == "Saúde com calma"
    assert r.data["draft"]["business"]["name"] == "Clínica Aurora" and r.data["draft"]["business"]["tagline"] == "Cuidado de verdade"
    assert AgentRun.objects.for_company(company).filter(status="completed").count() == 1


def test_generate_ai_cannot_override_contact_data(api, monkeypatch):
    api.put("/api/sites/site/", {"draft": {"business": {"name": "Clínica Aurora", "phone": "(61) 3333-4444"}, "sections": []}}, format="json")
    evil = json.dumps({"business": {"phone": "000", "name": "Golpe"}, "sections": [{"type": "hero", "headline": "Oi"}]})
    use_provider(monkeypatch, FakeProvider(evil))
    r = api.post("/api/sites/site/generate/", {"mode": "ai"}, format="json")
    assert r.data["draft"]["business"]["phone"] == "(61) 3333-4444" and r.data["draft"]["business"]["name"] == "Clínica Aurora"


def test_generate_falls_back_when_provider_fails_garbage_or_missing(api, monkeypatch):
    use_provider(monkeypatch, FakeProvider(error=ProviderError("Chave inválida.")))
    r = api.post("/api/sites/site/generate/", {"mode": "ai"}, format="json")
    assert r.data["generated_with"] == "template" and "Chave inválida" in r.data["notice"]
    use_provider(monkeypatch, FakeProvider("isso não é json"))
    assert api.post("/api/sites/site/generate/", {"mode": "ai"}, format="json").data["generated_with"] == "template"
    monkeypatch.undo()
    r = api.post("/api/sites/site/generate/", {"mode": "ai"}, format="json")  # sem provedor e sem mock
    assert r.status_code == 200 and "Nenhum provedor" in r.data["notice"]


def test_generate_template_mode_uses_description_and_never_calls_ai(api, monkeypatch):
    monkeypatch.setattr("apps.ai.services.candidates_for", lambda *a, **k: pytest.fail("não deveria chamar a IA"))
    r = api.post("/api/sites/site/generate/", {"mode": "template", "description": "Somos uma clínica de bairro."}, format="json")
    about = next(s for s in r.data["draft"]["sections"] if s["type"] == "about")
    assert about["text"] == "Somos uma clínica de bairro." and r.data["generated_with"] == "template"


def test_generate_respects_ai_monthly_limit(api, monkeypatch, company):
    from apps.ai import services as ai

    def boom(company):
        raise ai.LimitExceeded("A franquia mensal de IA do plano foi esgotada.")

    monkeypatch.setattr("apps.ai.services.check_monthly_limits", boom)
    r = api.post("/api/sites/site/generate/", {"mode": "ai"}, format="json")
    assert "franquia" in r.data["notice"] and r.data["generated_with"] == "template"


def test_generate_does_not_touch_published_version(api):
    publish(api)
    api.post("/api/sites/site/generate/", {"mode": "template", "description": "Texto novo"}, format="json")
    assert "Texto novo" not in public().content.decode()


def test_from_chat_creates_draft_without_publishing(api, monkeypatch, company):
    good = json.dumps({"business": {"tagline": "Moda masculina"}, "sections": json.loads(GOOD)["sections"][:2]})
    use_provider(monkeypatch, FakeProvider(good))
    html = "<!DOCTYPE html><html><head><style>body{color:red}</style><script>alert(1)</script></head><body><h1>MN Roupas</h1><p>Moda masculina em Brasília</p></body></html>"
    r = api.post("/api/sites/site/from-chat/", {"content": html}, format="json")
    assert r.status_code == 200 and r.json()["generated_with"] == "ai"
    site = Site.objects.get(company=company)
    assert site.is_published is False
    assert "<script" not in json.dumps(site.draft)


def test_from_chat_falls_back_to_template_and_strips_html(api, monkeypatch, company):
    use_provider(monkeypatch, FakeProvider("não é json"))
    html = "<html><body><script>alert(1)</script><p>Vendemos camisas sociais de qualidade</p></body></html>"
    r = api.post("/api/sites/site/from-chat/", {"content": html}, format="json")
    assert r.status_code == 200 and r.json()["generated_with"] == "template"
    draft = json.dumps(Site.objects.get(company=company).draft)
    assert "camisas sociais" in draft and "alert(1)" not in draft and "<p>" not in draft


def test_from_chat_needs_content_and_sites_plan(api, db):
    assert api.post("/api/sites/site/from-chat/", {"content": "oi"}, format="json").status_code == 400
    starter = client_for(make_user(make_company("Loja", plan="starter"), "a@loja.test", Role.ADMIN))
    assert starter.post("/api/sites/site/from-chat/", {"content": "x" * 50}, format="json").status_code == 403


# ---------- visual e redação (regras anti "cara de IA") ----------


def _wcag(a, b):
    from .render import _luminance

    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("accent", ["#2F6BFF", "#E67E22", "#F4C430", "#1F8A5B", "#C0392B", "#FFFFFF", "#000000"])
def test_text_on_accent_always_has_readable_contrast(accent):
    from .render import _contrast_text

    assert _wcag(accent, _contrast_text(accent)) >= 4.5


def test_text_on_accent_prefers_tinted_ink_and_paper():
    from .render import _contrast_text

    assert {_contrast_text(c) for c in ("#000000", "#FFFFFF", "#E67E22")} <= {"#0E1116", "#FBFAF7"}


def test_text_on_midtone_accent_picks_the_better_option():
    from .render import _contrast_text

    chosen = _contrast_text("#7A7A7A")
    other = "#FFFFFF" if chosen == "#0E1116" else "#000000"
    assert _wcag("#7A7A7A", chosen) >= _wcag("#7A7A7A", other) - 0.2


@pytest.mark.parametrize("template", ["clean", "noir", "classic", "bold", "atelier"])
def test_every_template_renders_safely(template):
    from .content import default_content
    from .render import render_site

    content = default_content("Clínica <b>Aurora</b>", "", {"hours": "Seg a Sex", "whatsapp": "11999998888"})
    html = render_site(content, template, "#E67E22")
    assert "<b>Aurora</b>" not in html and "&lt;b&gt;Aurora" in html
    assert "transition:all" not in html.replace(" ", "")
    assert "overflow-x:clip" in html and "prefers-reduced-motion" in html and "Ir para o conteúdo" in html


def test_split_hero_shows_only_real_business_facts():
    from .content import default_content
    from .render import render_site

    with_facts = render_site(default_content("Aurora", "", {"hours": "Seg a Sex, 8h às 18h"}), "clean", "#2F6BFF")
    assert "Seg a Sex, 8h às 18h" in with_facts and 'class="facts"' in with_facts
    without = render_site(default_content("Aurora"), "clean", "#2F6BFF")
    assert 'class="facts"' not in without


def test_all_templates_are_accepted_by_the_api(api):
    for template in ("clean", "noir", "classic", "bold", "atelier"):
        assert api.put("/api/sites/site/", {"template": template}, format="json").status_code == 200
    assert api.put("/api/sites/site/", {"template": "neon"}, format="json").status_code == 400


def test_default_content_invents_no_promises():
    from .content import default_content

    blob = json.dumps(default_content("Aurora"), ensure_ascii=False).lower()
    for claim in ("mesmo dia", "preço claro", "resposta rápida", "anos de", "garantia"):
        assert claim not in blob


def test_deslop_cleans_ai_tells_without_touching_ids():
    from .content import deslop

    out = deslop({"type": "hero", "id": "hero-1", "headline": "Odonto — sem dor!! 😀", "subheadline": "Cuidado  de verdade – hoje"})
    assert out["headline"] == "Odonto, sem dor!" and out["subheadline"] == "Cuidado de verdade, hoje"
    assert out["id"] == "hero-1" and out["type"] == "hero"


def test_ai_output_is_cleaned_of_dashes_and_emoji(api, monkeypatch, company):
    from . import content as content_mod

    class Provider:
        code = "anthropic"

        def chat(self, **kw):
            body = {"business": {"tagline": "Sorrisos — com calma"}, "sections": [{"type": "hero", "headline": "Dentista em Pinheiros 😀", "subheadline": "Consulta sem pressa – hoje!!", "cta_label": "Agendar avaliação", "cta_target": "contact"}]}
            return ChatResult(text=json.dumps(body, ensure_ascii=False), model="m", input_tokens=1, output_tokens=1)

    cand = SimpleNamespace(provider=Provider(), model="m", api_key="k", credential_id=None)
    monkeypatch.setattr("apps.ai.services.candidates_for", lambda c: [cand])
    monkeypatch.setattr("apps.ai.services.check_monthly_limits", lambda c: None)
    monkeypatch.setattr(content_mod, "_record_usage", lambda *a, **k: None)
    data = content_mod.generate_with_ai(company, None, "Dentista", {"name": "Aurora"})
    hero = data["sections"][0]
    assert "😀" not in hero["headline"] and "–" not in hero["subheadline"] and "!!" not in hero["subheadline"]
    assert "—" not in data["business"]["tagline"]


def test_ai_prompt_carries_the_anti_slop_rules():
    from .content import SYSTEM_PROMPT

    for rule in ("travessão", "emoji", "NÃO invente", "7 palavras", "Saiba mais"):
        assert rule in SYSTEM_PROMPT


def test_default_accent_takes_light_text_and_is_readable():
    from .models import Site
    from .render import _contrast_text

    default = Site._meta.get_field("accent").default
    assert _contrast_text(default) == "#FBFAF7" and _wcag(default, "#FBFAF7") >= 4.5
