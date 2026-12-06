import re

from rest_framework import serializers

from .agents import AGENTS
from .models import AgentConfig, AgentRun, AISettings, Conversation, Execution, Message, Mode, ProviderCode

MAX_QUESTION_CHARS = 8000
MAX_ATTACHMENTS = 3
MAX_ATTACHMENT_CHARS = 30_000
MAX_ATTACHMENTS_TOTAL = 60_000
TEXT_EXTENSIONS = (".txt", ".md", ".csv", ".json", ".log")
MODEL_NAME = re.compile(r"^[A-Za-z0-9._:/\-]{1,100}$")


class AttachmentSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    text = serializers.CharField(max_length=MAX_ATTACHMENT_CHARS, allow_blank=False, trim_whitespace=False)

    def validate_name(self, value):
        if not value.lower().endswith(TEXT_EXTENSIONS):
            raise serializers.ValidationError("Neste momento só são aceitos arquivos de texto (.txt, .md, .csv, .json, .log).")
        return value


class SendSerializer(serializers.Serializer):
    content = serializers.CharField(max_length=MAX_QUESTION_CHARS)
    conversation = serializers.IntegerField(required=False, allow_null=True)
    mode = serializers.ChoiceField(choices=Mode.choices, default=Mode.QUICK)
    agent = serializers.CharField(required=False, allow_blank=True, default="")
    attachments = AttachmentSerializer(many=True, required=False, default=list)

    def validate_attachments(self, value):
        if len(value) > MAX_ATTACHMENTS:
            raise serializers.ValidationError(f"Envie no máximo {MAX_ATTACHMENTS} arquivos por mensagem.")
        if sum(len(a["text"]) for a in value) > MAX_ATTACHMENTS_TOTAL:
            raise serializers.ValidationError("Os anexos são grandes demais. Envie trechos menores.")
        return value

    def validate(self, attrs):
        if attrs["mode"] == Mode.SPECIALIST and attrs["agent"] not in AGENTS:
            raise serializers.ValidationError({"agent": "Escolha o agente especialista."})
        return attrs


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ("id", "role", "content", "attachments", "execution", "created_at")


class ConversationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Conversation
        fields = ("id", "title", "created_at", "updated_at")
        read_only_fields = ("created_at", "updated_at")


class AgentRunSerializer(serializers.ModelSerializer):
    agent_name = serializers.SerializerMethodField()
    output = serializers.SerializerMethodField()
    task = serializers.SerializerMethodField()

    class Meta:
        model = AgentRun
        fields = (
            "id", "agent", "agent_name", "phase", "step", "task", "inputs_from", "status", "provider", "model",
            "fallback_from", "input_tokens", "output_tokens", "cost_usd", "cost_known", "duration_ms", "output",
            "error", "created_at",
        )

    def get_agent_name(self, obj):
        return AGENTS[obj.agent].name

    # Conteúdo das conversas só é visível ao dono e ao administrador da empresa.
    def get_output(self, obj):
        return obj.output if self.context.get("can_view_content") else None

    def get_task(self, obj):
        return obj.task if self.context.get("can_view_content") else None


class ExecutionSerializer(serializers.ModelSerializer):
    runs = AgentRunSerializer(many=True, read_only=True)
    answer = serializers.SerializerMethodField()
    duration_ms = serializers.SerializerMethodField()
    user_email = serializers.CharField(source="user.email", read_only=True)
    question = serializers.SerializerMethodField()

    class Meta:
        model = Execution
        fields = (
            "id", "conversation", "mode", "specialist_agent", "status", "cancel_requested", "error", "plan_source",
            "total_input_tokens", "total_output_tokens", "total_cost_usd", "started_at", "finished_at", "created_at",
            "duration_ms", "user_email", "question", "answer", "runs",
        )

    def get_answer(self, obj):
        message = next((m for m in obj.messages.all() if m.role == "assistant"), None)
        return MessageSerializer(message).data if message and self.context.get("can_view_content") else None

    def get_question(self, obj):
        return obj.question[:300] if self.context.get("can_view_content") else None

    def get_duration_ms(self, obj):
        if obj.started_at and obj.finished_at:
            return int((obj.finished_at - obj.started_at).total_seconds() * 1000)
        return None


class ExecutionListSerializer(ExecutionSerializer):
    """Versão resumida para o histórico (sem rodadas dos agentes)."""

    agents = serializers.SerializerMethodField()

    class Meta(ExecutionSerializer.Meta):
        fields = tuple(f for f in ExecutionSerializer.Meta.fields if f not in ("runs", "answer")) + ("agents",)

    def get_agents(self, obj):
        seen = []
        for run in obj.runs.all():
            if run.agent not in seen:
                seen.append(run.agent)
        return seen


class AgentConfigSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()

    class Meta:
        model = AgentConfig
        fields = ("code", "name", "role", "is_enabled", "can_collaborate", "provider", "model", "extra_instructions")
        read_only_fields = ("code",)

    def get_name(self, obj):
        return AGENTS[obj.code].name

    def get_role(self, obj):
        return AGENTS[obj.code].role

    def validate_provider(self, value):
        from django.conf import settings

        if value == ProviderCode.MOCK and not settings.AI_ALLOW_MOCK:
            raise serializers.ValidationError("O provedor simulado está desativado neste servidor.")
        return value

    def validate_model(self, value):
        if value and not MODEL_NAME.match(value):
            raise serializers.ValidationError("Nome de modelo inválido.")
        return value


class AISettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = AISettings
        fields = ("share_business_data", "max_agents_per_run", "monthly_cost_limit_usd")
        extra_kwargs = {"max_agents_per_run": {"min_value": 1, "max_value": 6}}


class ProviderWriteSerializer(serializers.Serializer):
    api_key = serializers.CharField(required=False, min_length=8, max_length=400, write_only=True, trim_whitespace=True)
    is_enabled = serializers.BooleanField(required=False)
    default_model = serializers.CharField(required=False, allow_blank=True, max_length=100)
    priority = serializers.IntegerField(required=False, min_value=1, max_value=99)
    input_price_per_mtok = serializers.DecimalField(required=False, allow_null=True, max_digits=10, decimal_places=4, min_value=0)
    output_price_per_mtok = serializers.DecimalField(required=False, allow_null=True, max_digits=10, decimal_places=4, min_value=0)

    def validate_api_key(self, value):
        if re.search(r"\s", value):
            raise serializers.ValidationError("A chave não pode conter espaços.")
        return value

    def validate_default_model(self, value):
        if value and not MODEL_NAME.match(value):
            raise serializers.ValidationError("Nome de modelo inválido.")
        return value
