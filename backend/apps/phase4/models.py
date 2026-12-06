from django.db import models
from apps.core.models import TenantModel


class KnowledgeDocument(TenantModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pendente"
        INDEXING = "indexing", "Indexando"
        READY = "ready", "Pronto"
        FAILED = "failed", "Falhou"
    title = models.CharField(max_length=240)
    source = models.CharField(max_length=500, blank=True)
    content = models.TextField(blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    error = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    class Meta:
        indexes = [models.Index(fields=["company", "status"])]


class KnowledgeChunk(TenantModel):
    document = models.ForeignKey(KnowledgeDocument, on_delete=models.CASCADE, related_name="chunks")
    ordinal = models.PositiveIntegerField()
    text = models.TextField()
    citation = models.CharField(max_length=500, blank=True)
    # Embeddings deliberately remain opaque/optional until a provider and vector backend are configured.
    embedding = models.JSONField(null=True, blank=True)
    class Meta:
        ordering = ["document_id", "ordinal"]
        constraints = [models.UniqueConstraint(fields=["document", "ordinal"], name="p4_chunk_doc_ordinal_uniq")]
        indexes = [models.Index(fields=["company", "document"])]


class AutomationRule(TenantModel):
    class Trigger(models.TextChoices):
        MANUAL = "manual", "Manual"
        MESSAGE_RECEIVED = "message_received", "Mensagem recebida"
        CONVERSATION_OPENED = "conversation_opened", "Conversa aberta"
    class Action(models.TextChoices):
        TAG_CONVERSATION = "tag_conversation", "Adicionar etiqueta"
        ASSIGN_CONVERSATION = "assign_conversation", "Atribuir conversa"
        SEND_TEMPLATE = "send_template", "Enviar template aprovado"
    name = models.CharField(max_length=160)
    trigger = models.CharField(max_length=32, choices=Trigger.choices)
    action = models.CharField(max_length=32, choices=Action.choices)
    parameters = models.JSONField(default=dict, blank=True)
    enabled = models.BooleanField(default=True)
    class Meta:
        indexes = [models.Index(fields=["company", "enabled", "trigger"])]


class AutomationRun(TenantModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pendente"
        SUCCEEDED = "succeeded", "Concluída"
        FAILED = "failed", "Falhou"
    rule = models.ForeignKey(AutomationRule, on_delete=models.CASCADE, related_name="runs")
    idempotency_key = models.CharField(max_length=200)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    input = models.JSONField(default=dict, blank=True)
    result = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company", "idempotency_key"], name="p4_run_company_idem_uniq")]
        indexes = [models.Index(fields=["company", "status"])]


class Conversation(TenantModel):
    class Status(models.TextChoices):
        OPEN = "open", "Aberta"
        PENDING = "pending", "Pendente"
        CLOSED = "closed", "Fechada"
    contact = models.ForeignKey("crm.Contact", null=True, blank=True, on_delete=models.SET_NULL, related_name="phase4_conversations")
    wa_id = models.CharField(max_length=64, blank=True, db_index=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    assigned_to = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="phase4_conversations")
    tags = models.JSONField(default=list, blank=True)
    last_message_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        indexes = [models.Index(fields=["company", "status", "last_message_at"])]


class Message(TenantModel):
    class Direction(models.TextChoices):
        INBOUND = "inbound", "Recebida"
        OUTBOUND = "outbound", "Enviada"
    class Status(models.TextChoices):
        RECEIVED = "received", "Recebida"
        QUEUED = "queued", "Na fila"
        SENT = "sent", "Enviada"
        DELIVERED = "delivered", "Entregue"
        READ = "read", "Lida"
        FAILED = "failed", "Falhou"
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    direction = models.CharField(max_length=8, choices=Direction.choices)
    body = models.TextField(blank=True)
    provider_message_id = models.CharField(max_length=160, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RECEIVED)
    payload = models.JSONField(default=dict, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["company", "provider_message_id"], condition=~models.Q(provider_message_id=""), name="p4_msg_company_provider_id_uniq")]
        indexes = [models.Index(fields=["company", "conversation", "created_at"])]
