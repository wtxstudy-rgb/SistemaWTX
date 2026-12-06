from rest_framework import serializers
from apps.core.serializers import TenantPrimaryKeyField
from apps.accounts.models import User
from apps.crm.models import Contact
from .models import KnowledgeDocument, KnowledgeChunk, AutomationRule, AutomationRun, Conversation, Message

class KnowledgeDocumentSerializer(serializers.ModelSerializer):
    content = serializers.CharField(allow_blank=True, max_length=200_000)
    class Meta:
        model = KnowledgeDocument
        fields = ["id", "title", "source", "content", "status", "error", "metadata", "created_at", "updated_at"]
        read_only_fields = ["status", "error", "created_at", "updated_at"]

class KnowledgeChunkSerializer(serializers.ModelSerializer):
    document = TenantPrimaryKeyField(queryset=KnowledgeDocument.objects.all())
    class Meta:
        model = KnowledgeChunk
        fields = ["id", "document", "ordinal", "text", "citation", "embedding", "created_at"]
        read_only_fields = ["embedding", "created_at"]

class AutomationRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = AutomationRule
        fields = ["id", "name", "trigger", "action", "parameters", "enabled", "created_at", "updated_at"]

class AutomationRunSerializer(serializers.ModelSerializer):
    rule = TenantPrimaryKeyField(queryset=AutomationRule.objects.all())
    class Meta:
        model = AutomationRun
        fields = ["id", "rule", "idempotency_key", "status", "input", "result", "error", "created_at"]
        read_only_fields = ["status", "result", "error", "created_at"]

class ConversationSerializer(serializers.ModelSerializer):
    contact = TenantPrimaryKeyField(queryset=Contact.objects.all(), required=False, allow_null=True)
    assigned_to = TenantPrimaryKeyField(queryset=User.objects.all(), required=False, allow_null=True)
    class Meta:
        model = Conversation
        fields = ["id", "contact", "wa_id", "status", "assigned_to", "tags", "last_message_at", "created_at", "updated_at"]
        read_only_fields = ["last_message_at", "created_at", "updated_at"]

class MessageSerializer(serializers.ModelSerializer):
    conversation = TenantPrimaryKeyField(queryset=Conversation.objects.all())
    class Meta:
        model = Message
        fields = ["id", "conversation", "direction", "body", "provider_message_id", "status", "payload", "created_at"]
        read_only_fields = ["provider_message_id", "status", "payload", "created_at"]
