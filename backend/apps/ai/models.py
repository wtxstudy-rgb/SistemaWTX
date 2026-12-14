from django.conf import settings
from django.db import models

from apps.core.models import TenantModel


class ProviderCode(models.TextChoices):
    OPENAI = "openai", "OpenAI (GPT)"
    ANTHROPIC = "anthropic", "Anthropic (Claude)"
    GEMINI = "gemini", "Google (Gemini)"
    MISTRAL = "mistral", "Mistral AI"
    GROQ = "groq", "Groq"
    OPENROUTER = "openrouter", "OpenRouter"
    MOCK = "mock", "Simulado (sem custo)"


class AgentCode(models.TextChoices):
    MASTER = "master", "WTX MASTER"
    ANALYST = "analyst", "WTX ANALYST"
    DEVELOPER = "developer", "WTX DEVELOPER"
    STRATEGIST = "strategist", "WTX STRATEGIST"
    CREATIVE = "creative", "WTX CREATIVE"
    RESEARCHER = "researcher", "WTX RESEARCHER"
    REVIEWER = "reviewer", "WTX REVIEWER"
    SECURITY = "security", "WTX SECURITY"


class ProviderCredential(TenantModel):
    """Credencial de um provedor para uma empresa. A chave fica criptografada (Fernet) e nunca é devolvida pela API."""

    provider = models.CharField(max_length=20, choices=ProviderCode.choices)
    api_key_encrypted = models.TextField(blank=True)
    key_hint = models.CharField(max_length=8, blank=True, help_text="Últimos caracteres, só para identificação.")
    is_enabled = models.BooleanField(default=True)
    default_model = models.CharField(max_length=100, blank=True)
    priority = models.PositiveSmallIntegerField(default=10, help_text="Menor número = tentado primeiro (fallback).")
    # Preços opcionais (USD por 1 milhão de tokens) para estimar custos de modelos fora da tabela interna.
    input_price_per_mtok = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    output_price_per_mtok = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    last_status = models.CharField(max_length=20, default="untested")  # untested | ok | error
    last_error = models.CharField(max_length=255, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["company", "provider"], name="uniq_provider_per_company")]
        ordering = ["priority", "id"]


class AISettings(TenantModel):
    """Preferências de IA da empresa (uma por empresa)."""

    # Por padrão nenhum dado do CRM é enviado a provedores externos. Quando ligado, só indicadores agregados vão.
    share_business_data = models.BooleanField(default=False)
    max_agents_per_run = models.PositiveSmallIntegerField(default=4)
    monthly_cost_limit_usd = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["company"], name="uniq_ai_settings_per_company")]


class AgentConfig(TenantModel):
    code = models.CharField(max_length=20, choices=AgentCode.choices)
    is_enabled = models.BooleanField(default=True)
    can_collaborate = models.BooleanField(default=True)
    provider = models.CharField(max_length=20, choices=ProviderCode.choices, blank=True)
    model = models.CharField(max_length=100, blank=True)
    extra_instructions = models.TextField(blank=True, max_length=2000)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["company", "code"], name="uniq_agent_per_company")]


class Conversation(TenantModel):
    """Conversa privada de um usuário com a IA."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_conversations")
    title = models.CharField(max_length=120, default="Nova conversa")

    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["company", "user", "-updated_at"])]


class Message(TenantModel):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10)  # user | assistant
    content = models.TextField()
    attachments = models.JSONField(default=list, blank=True)  # só nomes e tamanhos
    execution = models.ForeignKey(
        "Execution", null=True, blank=True, on_delete=models.SET_NULL, related_name="messages"
    )

    class Meta:
        ordering = ["created_at", "id"]


class Mode(models.TextChoices):
    QUICK = "quick", "Resposta rápida"
    COLLABORATIVE = "collaborative", "Modo colaborativo"
    SPECIALIST = "specialist", "Modo especialista"
    DEEP = "deep", "Análise profunda"


class ExecutionStatus(models.TextChoices):
    QUEUED = "queued", "Na fila"
    RUNNING = "running", "Em andamento"
    COMPLETED = "completed", "Concluída"
    FAILED = "failed", "Falhou"
    CANCELED = "canceled", "Interrompida"


class Execution(TenantModel):
    """Uma solicitação ao orquestrador, do pedido até a resposta final."""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="executions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_executions")
    mode = models.CharField(max_length=20, choices=Mode.choices)
    specialist_agent = models.CharField(max_length=20, blank=True)
    question = models.TextField()
    attachments_text = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=ExecutionStatus.choices, default=ExecutionStatus.QUEUED)
    cancel_requested = models.BooleanField(default=False)
    error = models.CharField(max_length=500, blank=True)
    plan_source = models.CharField(max_length=20, blank=True)  # llm | heuristic
    total_input_tokens = models.PositiveBigIntegerField(default=0)
    total_output_tokens = models.PositiveBigIntegerField(default=0)
    total_cost_usd = models.DecimalField(max_digits=12, decimal_places=6, default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    # Fila no PostgreSQL: `attempts` conta reivindicações e `heartbeat_at` prova que um worker ainda está vivo.
    attempts = models.PositiveSmallIntegerField(default=0)
    heartbeat_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company", "-created_at"]),
            models.Index(fields=["status", "created_at"], name="ai_exec_queue_idx"),
        ]


class RunStatus(models.TextChoices):
    COMPLETED = "completed", "Concluído"
    FAILED = "failed", "Falhou"


class AgentRun(TenantModel):
    """Uma chamada de um agente a um provedor. É o registro de auditoria de quem fez o quê, com qual modelo e custo."""

    execution = models.ForeignKey(Execution, on_delete=models.CASCADE, related_name="runs")
    agent = models.CharField(max_length=20, choices=AgentCode.choices)
    phase = models.CharField(max_length=20)  # quick | plan | work | review | draft | final
    step = models.PositiveSmallIntegerField(default=0)
    task = models.TextField(blank=True)
    inputs_from = models.JSONField(default=list, blank=True)  # agentes cujos resultados esta chamada recebeu
    status = models.CharField(max_length=20, choices=RunStatus.choices)
    provider = models.CharField(max_length=20, blank=True)
    model = models.CharField(max_length=100, blank=True)
    fallback_from = models.JSONField(default=list, blank=True)  # provedores que falharam antes deste
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=12, decimal_places=6, default=0)
    cost_known = models.BooleanField(default=False)
    own_key = models.BooleanField(default=False, help_text="Usou a chave do próprio cliente (não consome tokens da WTX).")
    duration_ms = models.PositiveIntegerField(default=0)
    output = models.TextField(blank=True)
    error = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["company", "-created_at"])]
