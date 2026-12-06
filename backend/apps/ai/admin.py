from django.contrib import admin

from .models import AgentConfig, AgentRun, AISettings, Conversation, Execution, Message, ProviderCredential


@admin.register(ProviderCredential)
class ProviderCredentialAdmin(admin.ModelAdmin):
    list_display = ("company", "provider", "key_hint", "is_enabled", "last_status")
    # A chave criptografada nunca é exibida nem editável pelo admin do Django.
    exclude = ("api_key_encrypted",)
    readonly_fields = ("key_hint", "last_status", "last_error", "last_checked_at")


@admin.register(Execution)
class ExecutionAdmin(admin.ModelAdmin):
    list_display = ("id", "company", "mode", "status", "total_input_tokens", "total_output_tokens", "created_at")
    list_filter = ("mode", "status")
    exclude = ("question", "attachments_text")  # conteúdo das conversas não é exibido no admin


admin.site.register(AgentConfig)
admin.site.register(AISettings)
