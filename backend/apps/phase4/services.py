import hashlib, hmac, json, logging
import httpx
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from . import embeddings
from .models import KnowledgeDocument, KnowledgeChunk, AutomationRule, AutomationRun, Conversation, Message

class IntegrationNotConfigured(RuntimeError):
    pass

class IntegrationError(RuntimeError):
    """A API externa respondeu com erro; a mensagem é segura para exibir (sem tokens)."""

log = logging.getLogger(__name__)

def index_document(document, chunk_size=1200):
    """Indexação lexical básica; embeddings ficam reservados, sem chamar serviço externo."""
    document.status = KnowledgeDocument.Status.INDEXING
    document.error = ""
    document.save(update_fields=["status", "error", "updated_at"])
    try:
        KnowledgeChunk.objects.for_company(document.company).filter(document=document).delete()
        content = document.content.strip()
        pieces = [content[i:i + chunk_size] for i in range(0, len(content), chunk_size) if content[i:i + chunk_size].strip()]
        vectors, meta = [None] * len(pieces), {k: v for k, v in (document.metadata or {}).items() if k not in ("embedding_model", "embedding_error")}
        if pieces and embeddings.enabled():
            try:
                vectors = embeddings.embed_documents(pieces)
                meta["embedding_model"] = embeddings.model_id()
            except embeddings.EmbeddingError as exc:
                # O documento continua utilizável pela busca textual; o erro fica visível para o administrador.
                meta["embedding_error"] = str(exc)
        KnowledgeChunk.objects.bulk_create([KnowledgeChunk(company=document.company, document=document, ordinal=i, text=p, citation=document.source or document.title, embedding=vectors[i]) for i, p in enumerate(pieces)])
        document.metadata = meta
        document.status = KnowledgeDocument.Status.READY
        document.save(update_fields=["status", "metadata", "updated_at"])
        return len(pieces)
    except Exception as exc:
        document.status, document.error = KnowledgeDocument.Status.FAILED, str(exc)[:2000]
        document.save(update_fields=["status", "error", "updated_at"])
        raise

def _lexical(terms, chunks):
    out = []
    for chunk in chunks:
        score = len(terms & {t for t in chunk.text.casefold().split()})
        if score:
            out.append((score, chunk))
    return out

def retrieve(company, query, limit=5):
    """Busca escopada ao tenant. Com embeddings ativos: similaridade semântica (cosseno) nos trechos vetorizados
    com o modelo atual + busca textual nos demais; sem embeddings (ou se o provedor falhar): só textual."""
    limit = max(1, min(limit, 20))
    terms = {t.casefold() for t in query.split() if len(t) > 1}
    chunks = list(KnowledgeChunk.objects.for_company(company).filter(document__status=KnowledgeDocument.Status.READY).select_related("document"))
    semantic, lexical_pool = [], chunks
    if embeddings.enabled() and query.strip():
        try:
            qv = embeddings.embed_query(query)
            current = embeddings.model_id()
            vectorized = [c for c in chunks if c.embedding and c.document.metadata.get("embedding_model") == current]
            for c in vectorized:
                score = embeddings.cosine(qv, c.embedding)
                if score >= settings.EMBEDDINGS_MIN_SCORE:
                    semantic.append((score, c))
            ids = {c.pk for c in vectorized}
            lexical_pool = [c for c in chunks if c.pk not in ids]  # trechos ainda sem vetor continuam buscáveis
        except embeddings.EmbeddingError:
            semantic, lexical_pool = [], chunks
    results = [(s, c, "semantic") for s, c in semantic] + [(float(s), c, "lexical") for s, c in _lexical(terms, lexical_pool)]
    results.sort(key=lambda x: (x[2] != "semantic", -x[0], x[1].document_id, x[1].ordinal))
    return [{"chunk_id": c.pk, "document_id": c.document_id, "text": c.text, "citation": c.citation or c.document.title, "score": round(s, 4) if m == "semantic" else int(s), "match": m} for s, c, m in results[:limit]]

ALLOWED_ACTIONS = {v for v, _ in AutomationRule.Action.choices}
def execute_rule(*, company, rule, idempotency_key, payload=None):
    if rule.company_id != company.pk or not rule.enabled:
        raise ValueError("Regra indisponível para esta empresa.")
    if rule.action not in ALLOWED_ACTIONS:
        raise ValueError("Action não permitida.")
    with transaction.atomic():
        run, created = AutomationRun.objects.get_or_create(company=company, idempotency_key=idempotency_key, defaults={"rule": rule, "input": payload or {}})
        if not created:
            if run.rule_id != rule.pk:
                raise ValueError("Chave de idempotência já usada por outra regra.")
            return run, False
        # No arbitrary code or dynamic dispatch from user-provided strings. Side effects are explicit and local.
        result = {"action": rule.action, "accepted": True}
        if rule.action == AutomationRule.Action.TAG_CONVERSATION:
            cid = (payload or {}).get("conversation_id")
            conversation = Conversation.objects.for_company(company).get(pk=cid)
            tag = str(rule.parameters.get("tag", ""))[:64]
            if tag and tag not in conversation.tags:
                conversation.tags = [*conversation.tags, tag]
                conversation.save(update_fields=["tags", "updated_at"])
            result["conversation_id"] = conversation.pk
        elif rule.action == AutomationRule.Action.ASSIGN_CONVERSATION:
            from apps.accounts.models import User
            conversation = Conversation.objects.for_company(company).get(pk=(payload or {}).get("conversation_id"))
            user = User.objects.filter(pk=rule.parameters.get("user_id"), company=company, is_active=True).first()
            if user is None:
                raise ValueError("Usuário da regra não pertence a esta empresa ou está inativo.")
            conversation.assigned_to = user
            conversation.save(update_fields=["assigned_to", "updated_at"])
            result["conversation_id"], result["assigned_to"] = conversation.pk, user.pk
        elif rule.action == AutomationRule.Action.SEND_TEMPLATE:
            conversation = Conversation.objects.for_company(company).get(pk=(payload or {}).get("conversation_id"))
            msg = send_whatsapp_template(conversation=conversation, name=str(rule.parameters.get("template", "")), language=str(rule.parameters.get("language", "pt_BR")))
            result["conversation_id"], result["message_id"] = conversation.pk, msg.pk
        run.status, run.result = AutomationRun.Status.SUCCEEDED, result
        run.save(update_fields=["status", "result", "updated_at"])
        return run, True

def verify_whatsapp_signature(raw_body, signature, app_secret=None):
    secret = app_secret or getattr(settings, "WHATSAPP_APP_SECRET", "")
    if not secret or not signature or not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)

GRAPH_URL = "https://graph.facebook.com/v21.0"

def whatsapp_phone_id(company):
    """phone_number_id mapeado a esta empresa em WHATSAPP_TENANT_PHONE_IDS (o mesmo mapa do webhook)."""
    for phone_id, company_id in getattr(settings, "WHATSAPP_TENANT_PHONE_IDS", {}).items():
        if str(company_id) == str(company.pk):
            return str(phone_id)
    return ""

def whatsapp_configured(company=None):
    if not getattr(settings, "WHATSAPP_ACCESS_TOKEN", ""):
        return False
    return bool(whatsapp_phone_id(company)) if company is not None else bool(getattr(settings, "WHATSAPP_TENANT_PHONE_IDS", {}))

def _graph_send(conversation, payload, body_for_record):
    company = conversation.company
    if not whatsapp_configured(company):
        raise IntegrationNotConfigured("WhatsApp Cloud API não configurada para esta empresa.")
    if not conversation.wa_id:
        raise ValueError("Conversa sem número de WhatsApp.")
    msg = Message.objects.create(company=company, conversation=conversation, direction=Message.Direction.OUTBOUND, body=body_for_record, status=Message.Status.QUEUED)
    try:
        response = httpx.post(
            f"{GRAPH_URL}/{whatsapp_phone_id(company)}/messages",
            headers={"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}"},
            json={"messaging_product": "whatsapp", "to": conversation.wa_id, **payload},
            timeout=15,
        )
    except httpx.HTTPError:
        msg.status, msg.payload = Message.Status.FAILED, {"error": "Falha de rede ao contatar a WhatsApp Cloud API."}
        msg.save(update_fields=["status", "payload", "updated_at"])
        raise IntegrationError("Falha de rede ao contatar a WhatsApp Cloud API.")
    if response.status_code >= 400:
        try:
            detail = str(response.json().get("error", {}).get("message", ""))[:200]
        except ValueError:
            detail = ""
        msg.status, msg.payload = Message.Status.FAILED, {"error": detail or f"HTTP {response.status_code}"}
        msg.save(update_fields=["status", "payload", "updated_at"])
        raise IntegrationError(f"A WhatsApp Cloud API recusou o envio ({response.status_code}). {detail}".strip())
    try:
        provider_id = str(response.json()["messages"][0]["id"])
    except (ValueError, KeyError, IndexError, TypeError):
        provider_id = ""
    msg.status, msg.provider_message_id = Message.Status.SENT, provider_id
    msg.save(update_fields=["status", "provider_message_id", "updated_at"])
    conversation.last_message_at = timezone.now()
    conversation.save(update_fields=["last_message_at", "updated_at"])
    return msg

def send_whatsapp(*, conversation, body):
    """Texto livre: a Meta só permite dentro de 24 h após a última mensagem do cliente; fora disso use template."""
    return _graph_send(conversation, {"type": "text", "text": {"body": body[:4000]}}, body)

def send_whatsapp_template(*, conversation, name, language="pt_BR"):
    if not name:
        raise ValueError("Regra sem nome de template.")
    return _graph_send(conversation, {"type": "template", "template": {"name": name, "language": {"code": language}}}, f"[template] {name}")

STATUS_MAP = {"sent": Message.Status.SENT, "delivered": Message.Status.DELIVERED, "read": Message.Status.READ, "failed": Message.Status.FAILED}
STATUS_ORDER = [Message.Status.QUEUED, Message.Status.SENT, Message.Status.DELIVERED, Message.Status.READ]

def apply_whatsapp_status(*, company, provider_id, status):
    """Atualiza o estado de entrega de uma mensagem enviada; nunca regride (ex.: lida -> entregue)."""
    new = STATUS_MAP.get(status)
    msg = Message.objects.for_company(company).filter(provider_message_id=provider_id, direction=Message.Direction.OUTBOUND).first()
    if not new or msg is None:
        return False
    if new != Message.Status.FAILED and msg.status in STATUS_ORDER and STATUS_ORDER.index(new) <= STATUS_ORDER.index(msg.status):
        return False
    msg.status = new
    msg.save(update_fields=["status", "updated_at"])
    return True

def fire_trigger(*, company, trigger, payload, event_key):
    """Executa as regras ativas do gatilho. Idempotente por (regra, evento). Falhas viram execuções 'failed', nunca quebram o fluxo."""
    runs = []
    for rule in AutomationRule.objects.for_company(company).filter(enabled=True, trigger=trigger):
        key = f"{trigger}:{rule.pk}:{event_key}"
        try:
            run, _ = execute_rule(company=company, rule=rule, idempotency_key=key, payload=payload)
        except Exception as exc:  # noqa: BLE001 — registramos e seguimos
            log.warning("automação %s falhou: %s", rule.pk, type(exc).__name__)
            run, _ = AutomationRun.objects.get_or_create(company=company, idempotency_key=key, defaults={"rule": rule, "input": payload})
            run.status, run.error = AutomationRun.Status.FAILED, str(exc)[:500]
            run.save(update_fields=["status", "error", "updated_at"])
        runs.append(run)
    return runs

def ingest_whatsapp_message(*, company, wa_id, body, provider_id, payload=None):
    with transaction.atomic():
        conversation = Conversation.objects.for_company(company).filter(wa_id=wa_id, status__in=["open", "pending"]).first()
        conversation_created = conversation is None
        if conversation is None:
            conversation = Conversation.objects.create(company=company, wa_id=wa_id, status=Conversation.Status.OPEN)
        conversation.just_created = conversation_created
        message, created = Message.objects.get_or_create(company=company, provider_message_id=provider_id, defaults={"conversation": conversation, "direction": Message.Direction.INBOUND, "body": body, "status": Message.Status.RECEIVED, "payload": payload or {}})
        if created:
            conversation.last_message_at = timezone.now()
            conversation.save(update_fields=["last_message_at", "updated_at"])
        return conversation, message, created
