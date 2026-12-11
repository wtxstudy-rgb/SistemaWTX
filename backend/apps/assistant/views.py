import logging
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.core.audit import client_ip
from apps.core.permissions import MinRole

from . import llm, tools
from .prompt import CLIENT_TOOL_NAMES, SECTION_IDS, SERVER_TOOL_NAMES, SYSTEM_PROMPT, TOOLS

log = logging.getLogger(__name__)
MAX_MESSAGES, MAX_TEXT, MAX_SERVER_LOOPS = 24, 2000, 3


def allow_assistant_origin(sender, request, **kwargs):
    """Libera CORS para /api/assistant/ somente para as origens configuradas (o site público)."""
    if not request.path.startswith("/api/assistant/"):
        return False
    origin = request.headers.get("origin", "")
    allowed = settings.ASSISTANT_ALLOWED_ORIGINS
    return bool(origin and (origin in allowed or (settings.DEBUG and not allowed)))


class AssistantThrottle(AnonRateThrottle):
    scope = "assistant"


def sanitize(messages):
    """O histórico vem do navegador e não é confiável: só blocos e ferramentas conhecidos, com tamanho limitado."""
    if not isinstance(messages, list):
        return None
    names = {t["name"] for t in TOOLS}
    out = []
    for m in messages[-MAX_MESSAGES:]:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
            return None
        c = m.get("content")
        if isinstance(c, str):
            out.append({"role": m["role"], "content": c[:MAX_TEXT]})
            continue
        if not isinstance(c, list):
            return None
        blocks = []
        for b in c:
            if not isinstance(b, dict):
                return None
            t = b.get("type")
            if t == "text" and isinstance(b.get("text"), str):
                if b["text"].strip():
                    blocks.append({"type": "text", "text": b["text"][:MAX_TEXT]})
            elif t == "tool_use" and m["role"] == "assistant" and isinstance(b.get("id"), str) and b.get("name") in names:
                blocks.append({"type": "tool_use", "id": b["id"][:80], "name": b["name"], "input": b["input"] if isinstance(b.get("input"), dict) else {}})
            elif t == "tool_result" and m["role"] == "user" and isinstance(b.get("tool_use_id"), str):
                item = {"type": "tool_result", "tool_use_id": b["tool_use_id"][:80], "content": str(b.get("content", ""))[:500]}
                if b.get("is_error"):
                    item["is_error"] = True
                blocks.append(item)
            else:
                return None
        if blocks:
            out.append({"role": m["role"], "content": blocks})
    while out and (out[0]["role"] != "user" or (isinstance(out[0]["content"], list) and any(b["type"] == "tool_result" for b in out[0]["content"]))):
        out.pop(0)
    return out or None


def _run_server_tools(blocks, ctx):
    results = []
    for b in blocks:
        if b["type"] == "tool_use" and b["name"] in SERVER_TOOL_NAMES:
            try:
                text, ok = tools.HANDLERS[b["name"]](b.get("input") or {}, ctx)
            except Exception:  # noqa: BLE001 — nunca vaza detalhes ao modelo/visitante
                log.exception("assistant tool %s falhou", b["name"])
                text, ok = "Erro interno ao executar a ferramenta.", False
            item = {"type": "tool_result", "tool_use_id": b["id"], "content": text}
            if not ok:
                item["is_error"] = True
            results.append(item)
    return results


class ChatView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AssistantThrottle]

    def post(self, request):
        if not settings.ASSISTANT_ENABLED:
            return Response({"error": "disabled"}, status=503)
        if len(request.body) > 60_000:
            return Response({"error": "too_large"}, status=413)
        messages = sanitize(request.data.get("messages"))
        if not messages:
            return Response({"error": "bad_messages"}, status=400)

        day_key = f"assistant:calls:{timezone.now():%Y%m%d}"
        cache.add(day_key, 0, 90_000)
        if cache.incr(day_key) > settings.ASSISTANT_DAILY_CALL_LIMIT:
            return Response({"error": "daily_limit"}, status=503)

        system = [{"type": "text", "text": SYSTEM_PROMPT}]
        page = request.data.get("page")
        if isinstance(page, dict) and page.get("section") in SECTION_IDS:
            system.append({"type": "text", "text": f'Contexto: o visitante está vendo a seção "{page["section"]}".'})

        ctx = {"ip": client_ip(request) or "unknown"}
        prefix = []
        try:
            for _ in range(MAX_SERVER_LOOPS):
                content, provider = llm.complete(system, messages, TOOLS)
                uses = [b for b in content if b["type"] == "tool_use"]
                server_results = _run_server_tools(content, ctx)
                client_uses = [b for b in uses if b["name"] in CLIENT_TOOL_NAMES]
                if client_uses or not uses:
                    return Response({"content": content, "stop_reason": "tool_use" if client_uses else "end_turn",
                                     "prefix": prefix, "server_results": server_results})
                step = [{"role": "assistant", "content": content}, {"role": "user", "content": server_results}]
                messages = messages + step
                prefix += step
        except llm.AllProvidersFailed:
            return Response({"error": "all_providers_failed"}, status=503)
        text = [{"type": "text", "text": "Não consegui concluir agora. Um especialista da WTX pode ajudar pelo WhatsApp."}]
        return Response({"content": text, "stop_reason": "end_turn", "prefix": prefix, "server_results": []})


class StatusView(APIView):
    """Estado do assistente para o painel (Integrações). Só administradores da empresa dona do site."""
    permission_classes = [type("AdminOnly", (MinRole,), {"min_role": "admin"})]

    def get(self, request):
        owner = tools.owner_company()
        is_owner = bool(owner and owner.pk == request.user.company_id)
        leads = 0
        if is_owner:
            from apps.crm.models import Contact, Origin
            since = timezone.now() - timedelta(days=30)
            leads = Contact.objects.for_company(owner).filter(origin=Origin.WEBSITE, created_at__gte=since, notes__startswith="Via chatbot").count()
        return Response({
            "enabled": settings.ASSISTANT_ENABLED,
            "is_owner_company": is_owner,
            "owner_configured": owner is not None,
            "providers": llm.configured(),
            "allowed_origins": settings.ASSISTANT_ALLOWED_ORIGINS,
            "leads_30d": leads,
        })
