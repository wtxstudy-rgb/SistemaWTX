import json
from django.conf import settings
from django.db.models import Count
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.core.mixins import TenantScopedMixin, RoleActionsMixin
from django.db.models import F
from apps.core.pagination import BoundedListPagination, BoundedTailListPagination
from apps.core.permissions import IsAnyCompanyMember, plan_feature
from . import embeddings
from .models import KnowledgeDocument, KnowledgeChunk, AutomationRule, AutomationRun, Conversation, Message
from .serializers import KnowledgeDocumentSerializer, KnowledgeChunkSerializer, AutomationRuleSerializer, AutomationRunSerializer, ConversationSerializer, MessageSerializer
from .services import retrieve, index_document, execute_rule, verify_whatsapp_signature, ingest_whatsapp_message, IntegrationNotConfigured, IntegrationError, send_whatsapp, apply_whatsapp_status, fire_trigger, whatsapp_configured

class TenantViewSet(RoleActionsMixin, TenantScopedMixin, viewsets.ModelViewSet):
    write_role = "staff"
    pagination_class = BoundedListPagination  # lista simples (como antes), mas limitada; ?page=N pagina de verdade

class KnowledgeDocumentViewSet(TenantViewSet):
    queryset = KnowledgeDocument.objects.order_by("-id")
    serializer_class = KnowledgeDocumentSerializer
    required_feature = "knowledge"

    def perform_create(self, serializer):
        from apps.billing.limits import enforce_knowledge

        enforce_knowledge(self.request.user.company, serializer.validated_data.get("content", ""))
        super().perform_create(serializer)

    @action(detail=True, methods=["post"])
    def index(self, request, pk=None):
        doc = self.get_object()
        count = index_document(doc)
        return Response({"status": doc.status, "chunks": count})

    @action(detail=False, methods=["post"])
    def reindex(self, request):
        """Reindexa todos os documentos da empresa (ex.: depois de ligar os embeddings)."""
        total = 0
        for doc in KnowledgeDocument.objects.for_company(request.user.company):
            try:
                total += index_document(doc)
            except Exception:  # noqa: BLE001 — o documento fica 'failed' com a mensagem; segue para o próximo
                continue
        return Response({"chunks": total, "semantic": embeddings.enabled()})

class KnowledgeChunkViewSet(TenantViewSet):
    queryset = KnowledgeChunk.objects.select_related("document")
    serializer_class = KnowledgeChunkSerializer
    required_feature = "knowledge"

class AutomationRuleViewSet(TenantViewSet):
    queryset = AutomationRule.objects.order_by("-id")
    serializer_class = AutomationRuleSerializer
    required_feature = "automations"

class AutomationRunViewSet(TenantViewSet):
    queryset = AutomationRun.objects.select_related("rule").order_by("-id")
    serializer_class = AutomationRunSerializer
    required_feature = "automations"
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            run, created = execute_rule(company=request.user.company, rule=values["rule"], idempotency_key=values["idempotency_key"], payload=values.get("input", {}))
        except IntegrationNotConfigured as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(self.get_serializer(run).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

class ConversationViewSet(TenantViewSet):
    queryset = Conversation.objects.select_related("contact", "assigned_to").order_by(F("last_message_at").desc(nulls_last=True), "-id")
    serializer_class = ConversationSerializer
    required_feature = "support"

    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        """Envia uma resposta pelo WhatsApp (texto livre; a Meta exige janela de 24 h)."""
        conversation = self.get_object()
        body = str(request.data.get("body", "")).strip()
        if not body or len(body) > 4000:
            return Response({"detail": "Informe a mensagem (até 4000 caracteres)."}, status=400)
        try:
            msg = send_whatsapp(conversation=conversation, body=body)
        except IntegrationNotConfigured as exc:
            return Response({"detail": str(exc)}, status=503)
        except IntegrationError as exc:
            return Response({"detail": str(exc)}, status=502)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(MessageSerializer(msg).data, status=201)

    @action(detail=False, methods=["get"], url_path="channel")
    def channel(self, request):
        return Response({"whatsapp_send_enabled": whatsapp_configured(request.user.company), "webhook_signature_configured": bool(getattr(settings, "WHATSAPP_APP_SECRET", ""))})

class MessageViewSet(TenantViewSet):
    queryset = Message.objects.select_related("conversation").order_by("created_at", "id")
    serializer_class = MessageSerializer
    required_feature = "support"
    pagination_class = BoundedTailListPagination  # na conversa, ficam as mensagens mais recentes, em ordem cronológica
    http_method_names = ["get", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        conversation = self.request.query_params.get("conversation")
        return qs.filter(conversation_id=conversation) if conversation and conversation.isdigit() else qs

class KnowledgeSearchView(APIView):
    permission_classes = [IsAnyCompanyMember, plan_feature("knowledge")]
    def get(self, request):
        query = request.query_params.get("q", "").strip()
        if not query:
            return Response({"detail": "Informe q."}, status=400)
        try:
            limit = int(request.query_params.get("limit", "5"))
        except ValueError:
            return Response({"detail": "limit inválido."}, status=400)
        return Response({"results": retrieve(request.user.company, query, limit)})

class WhatsAppWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    def get(self, request):
        mode = request.query_params.get("hub.mode")
        token = getattr(settings, "WHATSAPP_VERIFY_TOKEN", "")
        if token and mode == "subscribe" and request.query_params.get("hub.verify_token") == token:
            return HttpResponse(request.query_params.get("hub.challenge", ""), content_type="text/plain")
        return HttpResponse(status=403)
    def post(self, request):
        raw = request.body
        if not verify_whatsapp_signature(raw, request.headers.get("X-Hub-Signature-256", "")):
            return Response({"detail": "Assinatura inválida ou integração não configurada."}, status=403)
        try:
            data = json.loads(raw)
            if not isinstance(data, dict) or not isinstance(data.get("entry", []), list):
                return Response({"detail": "Payload inválido."}, status=400)
            # Restrict ingestion to phone-number IDs explicitly mapped in settings.
            mapping = getattr(settings, "WHATSAPP_TENANT_PHONE_IDS", {})
            count = 0
            for entry in data.get("entry", []):
                if not isinstance(entry, dict):
                    continue
                for change in entry.get("changes", []):
                    if not isinstance(change, dict):
                        continue
                    value = change.get("value", {})
                    if not isinstance(value, dict):
                        continue
                    phone_id = str(value.get("metadata", {}).get("phone_number_id", ""))
                    company_id = mapping.get(phone_id)
                    if not company_id:
                        continue
                    from apps.accounts.models import Company
                    company = Company.objects.filter(pk=company_id).first()
                    if company is None:
                        continue
                    for st in value.get("statuses", []):
                        if isinstance(st, dict) and st.get("id"):
                            apply_whatsapp_status(company=company, provider_id=str(st["id"]), status=str(st.get("status", "")))
                    for msg in value.get("messages", []):
                        if not isinstance(msg, dict) or not msg.get("id") or not msg.get("from"):
                            continue
                        conversation, message, created = ingest_whatsapp_message(company=company, wa_id=str(msg.get("from", "")), body=str(msg.get("text", {}).get("body", "")), provider_id=str(msg.get("id", "")), payload={"type": msg.get("type", "text")})
                        count += 1
                        if created:  # gatilhos só no primeiro recebimento (reentregas do webhook são ignoradas)
                            event = {"conversation_id": conversation.pk, "message_id": message.pk}
                            if getattr(conversation, "just_created", False):
                                fire_trigger(company=company, trigger="conversation_opened", payload=event, event_key=f"c{conversation.pk}")
                            fire_trigger(company=company, trigger="message_received", payload=event, event_key=f"m{message.pk}")
            return Response({"received": count})
        except (ValueError, TypeError, KeyError):
            return Response({"detail": "Payload inválido."}, status=400)

class BusinessMetricsView(APIView):
    permission_classes = [IsAnyCompanyMember]
    def get(self, request):
        company = request.user.company
        conv = Conversation.objects.for_company(company)
        msgs = Message.objects.for_company(company)
        docs = KnowledgeDocument.objects.for_company(company)
        return Response({"conversations": {"total": conv.count(), "by_status": list(conv.values("status").annotate(count=Count("id")).order_by("status"))}, "messages": {"total": msgs.count(), "inbound": msgs.filter(direction="inbound").count(), "outbound": msgs.filter(direction="outbound").count()}, "knowledge_documents": {"total": docs.count(), "by_status": list(docs.values("status").annotate(count=Count("id")).order_by("status"))}, "as_of": timezone.now().isoformat()})
