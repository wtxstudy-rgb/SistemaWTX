from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from apps.ai import services
from apps.ai.models import ProviderCredential
from apps.ai.providers import REAL_PROVIDERS
from apps.ai.providers.base import ChatResult

CALLBACK = "http://localhost:5173/conectar-ia"


@pytest.fixture
def wtx_ai(settings):
    settings.AI_ALLOW_MOCK = False
    settings.WTX_AI_ENABLED = True
    settings.WTX_AI_PROVIDER_ORDER = ["anthropic", "openai"]
    settings.WTX_AI_KEYS = {"anthropic": "", "openai": "sk-platform-key", "gemini": ""}
    settings.WTX_AI_MODELS = {"anthropic": "", "openai": "", "gemini": ""}


def test_platform_ai_off_by_default(company, settings):
    settings.AI_ALLOW_MOCK = False
    assert services.candidates_for(company) == []


def test_platform_ai_used_when_company_has_no_key(company, wtx_ai):
    cands = services.candidates_for(company)
    assert [c.provider.code for c in cands] == ["openai"]  # anthropic sem chave é ignorada
    assert cands[0].credential_id is None


def test_company_key_comes_before_platform(company, wtx_ai):
    cred = ProviderCredential(company=company, provider="groq")
    services.set_api_key(cred, "gsk-company-key")
    cred.save()
    assert [c.provider.code for c in services.candidates_for(company)] == ["groq", "openai"]


def test_status_ready_with_platform_ai(api, wtx_ai):
    data = api.get("/api/ai/status/").json()
    assert data["ready"] is True and data["platform"] is True and data["simulated"] is False


def test_status_not_ready_without_anything(api, settings):
    settings.AI_ALLOW_MOCK = False
    settings.WTX_AI_ENABLED = False
    assert api.get("/api/ai/status/").json()["ready"] is False


def test_openrouter_start_builds_pkce_url(api):
    r = api.post("/api/ai/openrouter/start/", {"callback_url": CALLBACK}, format="json")
    assert r.status_code == 200
    url = urlparse(r.json()["auth_url"])
    q = parse_qs(url.query)
    assert url.netloc == "openrouter.ai" and q["code_challenge_method"] == ["S256"]
    assert q["callback_url"] == [CALLBACK] and q["state"] and q["code_challenge"]


def test_openrouter_start_rejects_foreign_callback(api):
    r = api.post("/api/ai/openrouter/start/", {"callback_url": "https://evil.example/conectar-ia"}, format="json")
    assert r.status_code == 400


def _start(api):
    q = parse_qs(urlparse(api.post("/api/ai/openrouter/start/", {"callback_url": CALLBACK}, format="json").json()["auth_url"]).query)
    return q["state"][0]


def test_openrouter_finish_saves_encrypted_key(api, company, monkeypatch):
    sent = {}

    def fake_post(url, json=None, timeout=None):
        sent.update(json)
        return httpx.Response(200, json={"key": "sk-or-v1-abcdef123456"}, request=httpx.Request("POST", url))

    monkeypatch.setattr("apps.ai.openrouter.httpx.post", fake_post)
    state = _start(api)
    r = api.post("/api/ai/openrouter/finish/", {"code": "abc", "state": state}, format="json")
    assert r.status_code == 200 and r.json()["configured"] is True
    assert sent["code"] == "abc" and sent["code_verifier"] and sent["code_challenge_method"] == "S256"
    cred = ProviderCredential.objects.get(company=company, provider="openrouter")
    assert "sk-or-v1" not in cred.api_key_encrypted and cred.key_hint == "3456"
    assert "sk-or-v1" not in r.content.decode()


def test_openrouter_state_is_single_use(api, monkeypatch):
    monkeypatch.setattr(
        "apps.ai.openrouter.httpx.post",
        lambda url, json=None, timeout=None: httpx.Response(200, json={"key": "sk-or-v1-abcdef123456"}, request=httpx.Request("POST", url)),
    )
    state = _start(api)
    assert api.post("/api/ai/openrouter/finish/", {"code": "abc", "state": state}, format="json").status_code == 200
    assert api.post("/api/ai/openrouter/finish/", {"code": "abc", "state": state}, format="json").status_code == 400


def test_openrouter_finish_rejects_unknown_state(api):
    assert api.post("/api/ai/openrouter/finish/", {"code": "abc", "state": "nope"}, format="json").status_code == 400


def test_openrouter_finish_requires_admin(company, monkeypatch):
    from apps.accounts.models import Role
    from apps.ai.tests.conftest import make_api

    staff = make_api(company, "staff@acme.test", Role.STAFF)
    assert staff.post("/api/ai/openrouter/finish/", {"code": "a", "state": "b"}, format="json").status_code == 403


def test_openrouter_provider_sends_attribution_and_default_model(settings):
    settings.OPENROUTER_APP_URL = "https://app.example.com"
    p = REAL_PROVIDERS["openrouter"]
    assert p.default_model == settings.OPENROUTER_DEFAULT_MODEL
    assert p.extra_headers()["HTTP-Referer"] == "https://app.example.com"


def test_platform_ai_not_used_during_trial(company, wtx_ai):
    from apps.billing.models import SubscriptionStatus

    company.subscription.status = SubscriptionStatus.TRIALING
    company.subscription.save()
    assert services.candidates_for(company) == []
    assert services.has_ai_access(company) is True  # o teste continua podendo usar a própria chave
    assert services.platform_candidates()  # a chave da plataforma existe, só não é usada no teste


def test_status_platform_false_during_trial(api, company, wtx_ai):
    from apps.billing.models import SubscriptionStatus

    company.subscription.status = SubscriptionStatus.TRIALING
    company.subscription.save()
    data = api.get("/api/ai/status/").json()
    assert data["platform"] is False and data["ready"] is False
