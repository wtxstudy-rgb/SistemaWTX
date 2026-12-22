import pytest

from apps.ai.providers import REAL_PROVIDERS, ProviderAuthError, ProviderError, ProviderUnavailable
from apps.ai.providers import http as http_mod

OPENAI_OK = {"choices": [{"message": {"content": "olá"}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "model": "gpt-x"}


def capture(monkeypatch, module, response):
    calls = []

    def fake(url, *, headers, body):
        calls.append((url, headers, body))
        return response

    monkeypatch.setattr(module, "post_json", fake)
    return calls


def test_openai_request_and_response(monkeypatch):
    from apps.ai.providers import openai_compat

    calls = capture(monkeypatch, openai_compat, OPENAI_OK)
    r = REAL_PROVIDERS["openai"].chat(api_key="sk-abc12345", model="m", system="S", user="U", max_tokens=50)
    url, headers, body = calls[0]
    assert url.startswith("https://api.openai.com/")
    assert headers["Authorization"] == "Bearer sk-abc12345"
    assert body["max_completion_tokens"] == 50 and "max_tokens" not in body
    assert (r.text, r.input_tokens, r.output_tokens) == ("olá", 10, 5)


@pytest.mark.parametrize("code", ["mistral", "groq"])
def test_openai_compatible_use_max_tokens(monkeypatch, code):
    from apps.ai.providers import openai_compat

    calls = capture(monkeypatch, openai_compat, OPENAI_OK)
    REAL_PROVIDERS[code].chat(api_key="k" * 10, model="m", system="S", user="U", max_tokens=7)
    assert calls[0][2]["max_tokens"] == 7


def test_anthropic_shape(monkeypatch):
    from apps.ai.providers import anthropic

    calls = capture(monkeypatch, anthropic, {"content": [{"type": "text", "text": "oi"}], "usage": {"input_tokens": 3, "output_tokens": 2}})
    r = REAL_PROVIDERS["anthropic"].chat(api_key="k" * 10, model="m", system="S", user="U", max_tokens=9)
    _, headers, body = calls[0]
    assert headers["x-api-key"] == "k" * 10 and headers["anthropic-version"] == "2023-06-01"
    assert body["system"] == "S" and body["max_tokens"] == 9
    assert (r.text, r.input_tokens, r.output_tokens) == ("oi", 3, 2)


def test_gemini_key_in_header_not_url(monkeypatch):
    from apps.ai.providers import gemini

    calls = capture(monkeypatch, gemini, {"candidates": [{"content": {"parts": [{"text": "ok"}]}}], "usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 1}})
    REAL_PROVIDERS["gemini"].chat(api_key="AIzaSECRETSECRET", model="gemini-x", system="S", user="U", max_tokens=9)
    url, headers, _ = calls[0]
    assert "AIza" not in url and headers["x-goog-api-key"] == "AIzaSECRETSECRET"


def test_gemini_blocked_and_empty(monkeypatch):
    from apps.ai.providers import gemini

    capture(monkeypatch, gemini, {"promptFeedback": {"blockReason": "SAFETY"}})
    with pytest.raises(ProviderError, match="bloqueado"):
        REAL_PROVIDERS["gemini"].chat(api_key="k" * 10, model="m", system="S", user="U", max_tokens=9)


@pytest.mark.parametrize("bad", [{}, {"choices": []}, {"choices": [{"message": {"content": "  "}}]}])
def test_malformed_responses_raise_provider_error(monkeypatch, bad):
    from apps.ai.providers import openai_compat

    capture(monkeypatch, openai_compat, bad)
    with pytest.raises(ProviderError):
        REAL_PROVIDERS["openai"].chat(api_key="k" * 10, model="m", system="S", user="U", max_tokens=9)


class FakeResponse:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError
        return self._payload


@pytest.mark.parametrize(
    "status,exc",
    [(401, ProviderAuthError), (403, ProviderAuthError), (404, ProviderError), (429, ProviderUnavailable), (503, ProviderUnavailable)],
)
def test_http_status_mapping(monkeypatch, status, exc):
    monkeypatch.setattr(http_mod, "_http", lambda: type("C", (), {"post": staticmethod(lambda *a, **k: FakeResponse(status, {}))})())
    with pytest.raises(exc):
        http_mod.post_json("https://x", headers={}, body={})


def test_error_detail_redacts_key_like_strings(monkeypatch):
    payload = {"error": {"message": "bad key sk-ABCDEFGHIJKLMNOP provided"}}
    monkeypatch.setattr(http_mod, "_http", lambda: type("C", (), {"post": staticmethod(lambda *a, **k: FakeResponse(400, payload))})())
    with pytest.raises(ProviderError) as e:
        http_mod.post_json("https://x", headers={}, body={})
    assert "ABCDEFGH" not in str(e.value)


def test_network_failure_is_unavailable(monkeypatch):
    def boom(*a, **k):
        raise http_mod.httpx.ConnectError("x")

    monkeypatch.setattr(http_mod.httpx, "post", boom)
    with pytest.raises(ProviderUnavailable):
        http_mod.post_json("https://x", headers={}, body={})


def test_http_client_is_shared_and_keeps_connections_alive():
    first, second = http_mod._http(), http_mod._http()
    assert first is second
    assert "Authorization" not in first.headers and "x-goog-api-key" not in first.headers  # nenhuma chave fica no cliente
