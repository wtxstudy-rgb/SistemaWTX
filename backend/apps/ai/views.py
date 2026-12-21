from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db.models import Count, Prefetch, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from apps.billing.limits import PlanRateThrottle
from rest_framework.views import APIView

from apps.core.audit import log_action
from apps.core.permissions import EmailVerified, min_role

from . import openrouter, services
from .agents import AGENT_ORDER, AGENTS
from .models import (
    AgentConfig, AgentRun, Conversation, Execution, ExecutionStatus, Message, Mode, ProviderCredential, RunStatus,
)
from .providers import REAL_PROVIDERS, ProviderError, available_provider_codes, get_provider
from .serializers import (
    AgentConfigSerializer, AISettingsSerializer, ConversationSerializer, ExecutionListSerializer, ExecutionSerializer,
    MessageSerializer, ProviderWriteSerializer, SendSerializer,
)
from .tasks import dispatch

ACTIVE = (ExecutionStatus.QUEUED, ExecutionStatus.RUNNING)


class HasAIAccess(BasePermission):
    message = "O plano da sua empresa não inclui inteligência artificial."

    def has_permission(self, request, view):
        company = getattr(request.user, "company", None)
        return bool(company and services.has_ai_access(company))


STAFF = [min_role("staff"), HasAIAccess]
MANAGER = [min_role("manager"), HasAIAccess]
ADMIN = [min_role("admin"), HasAIAccess]


def is_admin(user) -> bool:
    return user.role == "admin"


class ConversationViewSet(viewsets.ModelViewSet):
    """Conversas são privadas: cada usuário só enxerga as próprias, nem o administrador lê as de outros."""

    serializer_class = ConversationSerializer
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_permissions(self):
        return [p() for p in STAFF]

    def get_queryset(self):
        return Conversation.objects.for_company(self.request.user.company).filter(user=self.request.user)

    def retrieve(self, request, *args, **kwargs):
        conversation = self.get_object()
        active = conversation.executions.filter(status__in=ACTIVE).order_by("-created_at").first()
        return Response(
            {
                **ConversationSerializer(conversation).data,
                "messages": MessageSerializer(conversation.messages.all(), many=True).data,
                "active_execution": active.id if active else None,
            }
        )

    def perform_destroy(self, instance):
        if instance.executions.filter(status__in=ACTIVE).exists():
            raise ValidationError("Interrompa a execução em andamento antes de excluir a conversa.")
        instance.delete()

    @action(detail=True, methods=["get"])
    def export(self, request, pk=None):
        """Exporta a conversa em Markdown (relatório)."""
        conversation = self.get_object()
        lines = [f"# {conversation.title}", "", f"_Exportado em {timezone.localtime():%d/%m/%Y %H:%M}_", ""]
        for message in conversation.messages.all():
            who = "Você" if message.role == "user" else "WTX Intelligence"
            lines += [f"## {who} — {timezone.localtime(message.created_at):%d/%m/%Y %H:%M}", "", message.content, ""]
        response = HttpResponse("\n".join(lines), content_type="text/markdown; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="conversa-{conversation.pk}.md"'
        return response


class SendView(APIView):
    permission_classes = [min_role("staff"), HasAIAccess, EmailVerified]
    throttle_classes = [ScopedRateThrottle, PlanRateThrottle]
    throttle_scope = "ai"

    def post(self, request):
        data = SendSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        user, company = request.user, request.user.company

        if v["mode"] in (Mode.COLLABORATIVE, Mode.DEEP) and not services.has_multi_agent(company):
            raise PermissionDenied("Os modos colaborativo e de análise profunda fazem parte do plano Enterprise.")
        if v["mode"] == Mode.SPECIALIST:
            cfg = services.ensure_agent_configs(company)[v["agent"]]
            if not cfg.is_enabled:
                raise ValidationError({"agent": "Este agente está desativado."})
        try:
            services.check_monthly_limits(company)
        except services.LimitExceeded as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS)

        if v.get("conversation"):
            conversation = Conversation.objects.for_company(company).filter(user=user, pk=v["conversation"]).first()
            if conversation is None:
                raise NotFound("Conversa não encontrada.")
            if conversation.executions.filter(status__in=ACTIVE).exists():
                return Response(
                    {"detail": "Aguarde a resposta atual ou interrompa-a antes de enviar outra mensagem."},
                    status=status.HTTP_409_CONFLICT,
                )
        else:
            conversation = Conversation.objects.create(company=company, user=user, title=v["content"][:60].strip() or "Nova conversa")

        attachments = v["attachments"]
        execution = Execution.objects.create(
            company=company, conversation=conversation, user=user, mode=v["mode"],
            specialist_agent=v["agent"] if v["mode"] == Mode.SPECIALIST else "",
            question=v["content"],
            attachments_text="\n\n".join(f"[{a['name']}]\n{a['text']}" for a in attachments),
        )
        message = Message.objects.create(
            company=company, conversation=conversation, role="user", content=v["content"], execution=execution,
            attachments=[{"name": a["name"], "chars": len(a["text"])} for a in attachments],
        )
        log_action("ai.execution.started", request=request, target=execution, mode=v["mode"])
        dispatch(execution)
        execution.refresh_from_db()
        return Response(
            {
                "conversation": ConversationSerializer(conversation).data,
                "message": MessageSerializer(message).data,
                "execution": {"id": execution.id, "status": execution.status},
            },
            status=status.HTTP_201_CREATED,
        )


class ExecutionView(APIView):
    """Acompanha uma execução. O dono e o administrador veem o conteúdo; gerentes veem apenas métricas."""

    permission_classes = [min_role("staff"), HasAIAccess]

    def _get(self, request, pk):
        qs = Execution.objects.for_company(request.user.company)
        if request.user.role in ("staff",):
            qs = qs.filter(user=request.user)
        execution = qs.filter(pk=pk).prefetch_related(
            "runs", Prefetch("messages", queryset=Message.objects.filter(role="assistant"))
        ).select_related("user").first()
        if execution is None:
            raise NotFound("Execução não encontrada.")
        return execution

    def get(self, request, pk):
        execution = self._get(request, pk)
        can_view = execution.user_id == request.user.id or is_admin(request.user)
        return Response(ExecutionSerializer(execution, context={"can_view_content": can_view}).data)


class ExecutionCancelView(ExecutionView):
    def post(self, request, pk):
        execution = self._get(request, pk)
        if execution.user_id != request.user.id and not is_admin(request.user):
            raise PermissionDenied("Somente quem iniciou a execução, ou um administrador, pode interrompê-la.")
        if execution.status not in ACTIVE:
            return Response({"detail": "A execução já terminou."}, status=status.HTTP_409_CONFLICT)
        execution.cancel_requested = True
        fields = ["cancel_requested", "updated_at"]
        if execution.status == ExecutionStatus.QUEUED:
            execution.status = ExecutionStatus.CANCELED
            execution.error = "Execução interrompida pelo usuário."
            execution.finished_at = timezone.now()
            fields += ["status", "error", "finished_at"]
        execution.save(update_fields=fields)
        log_action("ai.execution.canceled", request=request, target=execution)
        return Response({"id": execution.id, "status": execution.status, "cancel_requested": True})


# ---------------- AI Control Center ----------------

class AgentViewSet(viewsets.ModelViewSet):
    serializer_class = AgentConfigSerializer
    lookup_field = "code"
    http_method_names = ["get", "patch", "head", "options"]
    pagination_class = None

    def get_permissions(self):
        return [p() for p in (ADMIN if self.request.method == "PATCH" else STAFF)]

    def get_queryset(self):
        services.ensure_agent_configs(self.request.user.company)
        order = {c: i for i, c in enumerate(AGENT_ORDER)}
        return sorted(AgentConfig.objects.for_company(self.request.user.company), key=lambda a: order[a.code])

    def get_object(self):
        code = self.kwargs["code"]
        agent = next((a for a in self.get_queryset() if a.code == code), None)
        if agent is None:
            raise NotFound("Agente não encontrado.")
        return agent

    def list(self, request, *args, **kwargs):
        data = self.get_serializer(self.get_queryset(), many=True).data
        if request.user.role == "staff":  # configuração fina é só para quem administra
            data = [{k: v for k, v in a.items() if k not in ("provider", "model", "extra_instructions")} for a in data]
        return Response(data)

    def perform_update(self, serializer):
        from apps.billing.limits import enforce_agents

        if serializer.validated_data.get("is_enabled") and not serializer.instance.is_enabled:
            enforce_agents(self.request.user.company, serializer.instance)
        agent = serializer.save()
        log_action("ai.agent.updated", request=self.request, target=agent, code=agent.code, enabled=agent.is_enabled)


def provider_payload(code, credential):
    provider = get_provider(code)
    base = {"code": code, "label": provider.label, "default_model": provider.default_model, "needs_key": provider.needs_key}
    if code == "mock":
        return {**base, "configured": True, "is_enabled": True, "key_hint": "", "model": provider.default_model,
                "priority": 0, "last_status": "ok", "last_error": "", "last_checked_at": None,
                "input_price_per_mtok": None, "output_price_per_mtok": None, "simulated": True}
    c = credential
    return {
        **base, "configured": bool(c and c.api_key_encrypted), "is_enabled": bool(c and c.is_enabled),
        "key_hint": c.key_hint if c else "", "model": (c.default_model if c and c.default_model else provider.default_model),
        "custom_model": bool(c and c.default_model),
        "priority": c.priority if c else 10, "last_status": c.last_status if c else "untested",
        "last_error": c.last_error if c else "", "last_checked_at": c.last_checked_at if c else None,
        "input_price_per_mtok": c.input_price_per_mtok if c else None,
        "output_price_per_mtok": c.output_price_per_mtok if c else None, "simulated": False,
    }


class StatusView(APIView):
    """Estado da IA para qualquer funcionário: o chat avisa antes de enviar quando não há provedor pronto.

    Não revela chaves nem nomes de provedores; só se há ao menos um provedor real ativo ou o modo simulado.
    """

    permission_classes = [min_role("viewer"), HasAIAccess]

    def get(self, request):
        company = request.user.company
        real = ProviderCredential.objects.for_company(company).filter(is_enabled=True).exclude(api_key_encrypted="").count()
        platform = bool(services.platform_candidates()) and services.is_paying(company)
        simulated = bool(settings.AI_ALLOW_MOCK) and real == 0 and not platform
        return Response({
            "ready": real > 0 or platform or simulated, "providers": real, "simulated": simulated,
            "platform": platform,
        })


class ProviderListView(APIView):
    permission_classes = [min_role("manager"), HasAIAccess]

    def get(self, request):
        credentials = {c.provider: c for c in ProviderCredential.objects.for_company(request.user.company)}
        return Response([provider_payload(code, credentials.get(code)) for code in available_provider_codes()])


class ProviderDetailView(APIView):
    permission_classes = [min_role("admin"), HasAIAccess]

    def _provider(self, code):
        if code not in REAL_PROVIDERS:
            raise NotFound("Provedor não encontrado.")
        return REAL_PROVIDERS[code]

    def put(self, request, code):
        self._provider(code)
        data = ProviderWriteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        credential = ProviderCredential.objects.for_company(request.user.company).filter(provider=code).first()
        if credential is None:
            if "api_key" not in v:
                raise ValidationError({"api_key": "Informe a chave de API para configurar este provedor."})
            credential = ProviderCredential(company=request.user.company, provider=code)
        try:
            if "api_key" in v:
                services.set_api_key(credential, v["api_key"])
        except ImproperlyConfigured:
            return Response(
                {"detail": "O servidor não tem CREDENTIALS_ENCRYPTION_KEY configurada; não é possível guardar chaves com segurança."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        for field in ("is_enabled", "default_model", "priority", "input_price_per_mtok", "output_price_per_mtok"):
            if field in v:
                setattr(credential, field, v[field])
        credential.save()
        # A chave nunca entra no log de auditoria nem na resposta.
        log_action("ai.provider.updated", request=request, target=credential, provider=code, key_changed="api_key" in v)
        return Response(provider_payload(code, credential))

    def delete(self, request, code):
        self._provider(code)
        credential = ProviderCredential.objects.for_company(request.user.company).filter(provider=code).first()
        if credential is None:
            raise NotFound("Provedor não configurado.")
        credential.delete()
        log_action("ai.provider.deleted", request=request, provider=code)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProviderTestView(APIView):
    """Faz uma chamada mínima para validar a chave e o modelo. Consome uma quantidade ínfima de tokens do provedor."""

    permission_classes = [min_role("admin"), HasAIAccess]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai_test"

    def post(self, request, code):
        if code not in REAL_PROVIDERS:
            raise NotFound("Provedor não encontrado.")
        credential = ProviderCredential.objects.for_company(request.user.company).filter(provider=code).first()
        if credential is None or not credential.api_key_encrypted:
            raise ValidationError("Cadastre a chave de API antes de testar.")
        from apps.core.crypto import decrypt_secret

        provider = REAL_PROVIDERS[code]
        model = credential.default_model or provider.default_model
        ok, error = True, ""
        try:
            provider.chat(
                api_key=decrypt_secret(credential.api_key_encrypted), model=model,
                system="Responda apenas com a palavra: ok", user="teste de conexão", max_tokens=16,
            )
        except (ProviderError, ValueError) as exc:
            ok, error = False, str(exc)[:255]
        credential.last_status = "ok" if ok else "error"
        credential.last_error = error
        credential.last_checked_at = timezone.now()
        credential.save(update_fields=["last_status", "last_error", "last_checked_at", "updated_at"])
        log_action("ai.provider.tested", request=request, provider=code, ok=ok)
        return Response({"ok": ok, "error": error, "model": model})


class OpenRouterStartView(APIView):
    """Começa o login no OpenRouter. O front-end manda o cliente para o endereço devolvido."""

    permission_classes = [min_role("admin"), HasAIAccess]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai_test"

    def post(self, request):
        callback = str(request.data.get("callback_url", ""))
        allowed = [o.rstrip("/") for o in settings.CORS_ALLOWED_ORIGINS] or []
        origin = callback.split("/conectar-ia")[0].rstrip("/")
        if not callback.endswith("/conectar-ia") or (allowed and origin not in allowed and not settings.DEBUG):
            raise ValidationError({"callback_url": "Endereço de retorno inválido."})
        url = openrouter.start(company_id=request.user.company_id, user_id=request.user.id, callback_url=callback)
        return Response({"auth_url": url})


class OpenRouterFinishView(APIView):
    """Conclui o login: troca o código pela chave do cliente e a guarda criptografada."""

    permission_classes = [min_role("admin"), HasAIAccess]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai_test"

    def post(self, request):
        code, state = str(request.data.get("code", ""))[:500], str(request.data.get("state", ""))[:200]
        if not code or not state:
            raise ValidationError("Código ou estado ausente.")
        try:
            api_key = openrouter.finish(company_id=request.user.company_id, user_id=request.user.id, code=code, state=state)
            credential = (
                ProviderCredential.objects.for_company(request.user.company).filter(provider="openrouter").first()
                or ProviderCredential(company=request.user.company, provider="openrouter", priority=1)
            )
            services.set_api_key(credential, api_key)
        except ImproperlyConfigured:
            return Response({"detail": "O servidor não tem CREDENTIALS_ENCRYPTION_KEY configurada."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except ProviderError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        credential.is_enabled = True
        credential.last_status = "ok"
        credential.save()
        log_action("ai.provider.connected", request=request, target=credential, provider="openrouter")
        return Response(provider_payload("openrouter", credential))


class SettingsView(APIView):
    def get_permissions(self):
        return [p() for p in (ADMIN if self.request.method == "PATCH" else MANAGER)]

    def get(self, request):
        return Response(AISettingsSerializer(services.get_ai_settings(request.user.company)).data)

    def patch(self, request):
        instance = services.get_ai_settings(request.user.company)
        serializer = AISettingsSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        log_action("ai.settings.updated", request=request, **{k: str(v) for k, v in serializer.validated_data.items()})
        return Response(serializer.data)


class UsageView(APIView):
    permission_classes = [min_role("manager"), HasAIAccess]

    def get(self, request):
        company = request.user.company
        try:
            days = int(request.query_params.get("days", 30))
        except ValueError:
            raise ValidationError({"days": "Informe um número inteiro."})
        if not 1 <= days <= 365:
            raise ValidationError({"days": "Use um valor entre 1 e 365."})

        plan = services.plan_for(company)
        month = services.usage_totals(company)
        runs = AgentRun.objects.for_company(company).filter(created_at__gte=services.month_start())

        def group(field):
            rows = runs.values(field).annotate(
                calls=Count("id"), tokens=Sum("input_tokens") + Sum("output_tokens"), cost=Sum("cost_usd")
            )
            return [
                {field: r[field], "calls": r["calls"], "tokens": r["tokens"] or 0, "cost_usd": str(r["cost"] or 0)}
                for r in rows.order_by("-tokens")
            ]

        since, by_day = services.daily_usage(company, days)
        daily = []
        for i in range(days):
            day = (since + timedelta(days=i)).date()
            row = by_day.get(day)
            daily.append({"date": day.isoformat(), "tokens": (row["tokens"] if row else 0) or 0, "cost_usd": str(row["cost"]) if row else "0"})

        statuses = dict(
            Execution.objects.for_company(company).filter(created_at__gte=services.month_start())
            .values_list("status").annotate(n=Count("id"))
        )
        return Response(
            {
                "month": {
                    "tokens": month["tokens"], "input_tokens": month["input_tokens"], "output_tokens": month["output_tokens"],
                    "cost_usd": str(month["cost_usd"]), "calls": month["calls"],
                    "calls_without_price": month["calls_without_price"],
                    "token_limit": plan.ai_monthly_token_limit if plan else 0,
                    "cost_limit_usd": str(services.get_ai_settings(company).monthly_cost_limit_usd)
                    if services.get_ai_settings(company).monthly_cost_limit_usd is not None else None,
                },
                "executions": statuses,
                "by_provider": group("provider"),
                "by_agent": group("agent"),
                "daily": daily,
                "cost_is_estimate": True,
            }
        )


class ActivityView(APIView):
    """Histórico de execuções da empresa (métricas para gerentes; conteúdo só para dono e administrador)."""

    permission_classes = [min_role("manager"), HasAIAccess]

    def get(self, request):
        qs = (
            Execution.objects.for_company(request.user.company).select_related("user")
            .prefetch_related("runs", "messages").order_by("-created_at")
        )
        limit = 30
        items = list(qs[:limit])
        result = []
        for item in items:
            can_view = item.user_id == request.user.id or is_admin(request.user)
            result.append(ExecutionListSerializer(item, context={"can_view_content": can_view}).data)
        return Response({"results": result})
