"""Chamada de LLM com ferramentas e fila de provedores (Claude, ChatGPT, Gemini).

A fila vive no cache do Django (compartilhado entre workers quando há Redis). Quando um provedor falha
(crédito esgotado, chave inválida, limite, queda), ele vai para o final da fila e entra em descanso.
As chaves são da plataforma (variáveis de ambiente), nunca das empresas clientes.
"""
import json
import logging
import secrets

from django.conf import settings
from django.core.cache import cache

from apps.ai.providers.base import ProviderAuthError, ProviderError, ProviderUnavailable
from apps.ai.providers.http import post_json

log = logging.getLogger(__name__)
QUEUE_KEY = "assistant:queue"
COOLDOWN_KEY = "assistant:cooldown:%s"


class AllProvidersFailed(Exception):
    pass


def _strip(schema):
    if isinstance(schema, dict):
        return {k: _strip(v) for k, v in schema.items() if k not in ("maxLength", "additionalProperties")}
    if isinstance(schema, list):
        return [_strip(v) for v in schema]
    return schema


def _system_text(system):
    return "\n\n".join(s["text"] for s in system)


def _tool_names(messages):
    out = {}
    for m in messages:
        if isinstance(m["content"], list):
            for b in m["content"]:
                if b.get("type") == "tool_use":
                    out[b["id"]] = b["name"]
    return out


def _anthropic(key, model, system, messages, tools):
    data = post_json(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        body={"model": model, "max_tokens": 700, "system": system, "tools": tools, "messages": messages},
    )
    return [b for b in data.get("content", []) if b.get("type") in ("text", "tool_use")]


def _openai(key, model, system, messages, tools):
    msgs = [{"role": "system", "content": _system_text(system)}]
    for m in messages:
        if isinstance(m["content"], str):
            msgs.append({"role": m["role"], "content": m["content"]})
        elif m["role"] == "assistant":
            text = "\n".join(b["text"] for b in m["content"] if b["type"] == "text")
            calls = [{"id": b["id"], "type": "function", "function": {"name": b["name"], "arguments": json.dumps(b.get("input") or {})}}
                     for b in m["content"] if b["type"] == "tool_use"]
            item = {"role": "assistant", "content": text or None}
            if calls:
                item["tool_calls"] = calls
            msgs.append(item)
        else:
            for b in m["content"]:
                if b["type"] == "tool_result":
                    msgs.append({"role": "tool", "tool_call_id": b["tool_use_id"], "content": str(b["content"])})
                elif b["type"] == "text":
                    msgs.append({"role": "user", "content": b["text"]})
    data = post_json(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}", "content-type": "application/json"},
        body={"model": model, "max_tokens": 700, "messages": msgs,
              "tools": [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["input_schema"]}} for t in tools]},
    )
    msg = (data.get("choices") or [{}])[0].get("message") or {}
    out = []
    if msg.get("content"):
        out.append({"type": "text", "text": msg["content"]})
    for c in msg.get("tool_calls") or []:
        try:
            args = json.loads(c["function"].get("arguments") or "{}")
        except ValueError:
            args = {}
        out.append({"type": "tool_use", "id": c.get("id") or "call_" + secrets.token_hex(5), "name": c["function"]["name"], "input": args})
    return out


def _gemini(key, model, system, messages, tools):
    names = _tool_names(messages)
    contents = []
    for m in messages:
        role = "model" if m["role"] == "assistant" else "user"
        if isinstance(m["content"], str):
            contents.append({"role": role, "parts": [{"text": m["content"]}]})
            continue
        parts = []
        for b in m["content"]:
            if b["type"] == "text":
                parts.append({"text": b["text"]})
            elif b["type"] == "tool_use":
                parts.append({"functionCall": {"name": b["name"], "args": b.get("input") or {}}})
            elif b["type"] == "tool_result":
                parts.append({"functionResponse": {"name": names.get(b["tool_use_id"], "tool"), "response": {"result": str(b["content"]), "error": bool(b.get("is_error"))}}})
        if parts:
            contents.append({"role": role, "parts": parts})
    decls = []
    for t in tools:
        d = {"name": t["name"], "description": t["description"]}
        if t["input_schema"].get("properties"):
            d["parameters"] = _strip(t["input_schema"])
        decls.append(d)
    data = post_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": key, "content-type": "application/json"},
        body={"systemInstruction": {"parts": [{"text": _system_text(system)}]}, "contents": contents,
              "tools": [{"functionDeclarations": decls}], "generationConfig": {"maxOutputTokens": 700}},
    )
    parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
    out = []
    for p in parts:
        if p.get("text"):
            out.append({"type": "text", "text": p["text"]})
        elif p.get("functionCall"):
            out.append({"type": "tool_use", "id": "call_" + secrets.token_hex(5), "name": p["functionCall"]["name"], "input": p["functionCall"].get("args") or {}})
    return out


PROVIDERS = {
    "anthropic": {"fn": _anthropic, "model": "claude-haiku-5-5"},
    "openai": {"fn": _openai, "model": "gpt-4o-mini"},
    "gemini": {"fn": _gemini, "model": "gemini-2.5-flash"},
}


def _key(name):
    return settings.ASSISTANT_KEYS.get(name, "")


def configured():
    return [n for n in settings.ASSISTANT_PROVIDER_ORDER if n in PROVIDERS and _key(n)]


def build_queue():
    wanted = configured()
    queue = [n for n in (cache.get(QUEUE_KEY) or []) if n in wanted]
    queue += [n for n in wanted if n not in queue]
    ready = [n for n in queue if not cache.get(COOLDOWN_KEY % n)]
    resting = [n for n in queue if cache.get(COOLDOWN_KEY % n)]
    return ready + resting, queue


def _demote(name, queue, seconds):
    cache.set(COOLDOWN_KEY % name, 1, seconds)
    cache.set(QUEUE_KEY, [n for n in queue if n != name] + [name], None)


def complete(system, messages, tools):
    """Devolve (blocos, nome_do_provedor). Levanta AllProvidersFailed se todos falharem."""
    order, queue = build_queue()
    if not order:
        raise AllProvidersFailed("nenhum provedor configurado")
    for name in order:
        spec = PROVIDERS[name]
        model = settings.ASSISTANT_MODELS.get(name) or spec["model"]
        try:
            blocks = spec["fn"](_key(name), model, system, messages, tools)
            if not blocks:
                raise ProviderError("resposta vazia")
            return blocks, name
        except ProviderAuthError:
            log.warning("assistant: provedor %s com chave/credito invalido", name)
            _demote(name, queue, settings.ASSISTANT_COOLDOWN_AUTH)
        except ProviderUnavailable:
            log.warning("assistant: provedor %s indisponivel/limitado", name)
            _demote(name, queue, settings.ASSISTANT_COOLDOWN_RATE)
        except ProviderError as exc:
            log.warning("assistant: provedor %s falhou: %s", name, str(exc)[:120])
            _demote(name, queue, settings.ASSISTANT_COOLDOWN_ERROR)
    raise AllProvidersFailed("todos os provedores falharam")
