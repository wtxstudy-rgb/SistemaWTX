from django.contrib import admin

from .models import Campaign, ContactConsent, Message, MessageTemplate


@admin.register(MessageTemplate)
class MessageTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "company", "channel")
    list_filter = ("channel",)


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("name", "company", "kind", "status", "queued_count", "skipped_count")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "company", "channel", "kind", "status", "attempts", "backend")
    list_filter = ("status", "channel", "kind")
    search_fields = ("error",)  # o destino (dado pessoal) não é pesquisável aqui
    readonly_fields = [f.name for f in Message._meta.fields]

    def has_add_permission(self, request):
        return False


admin.site.register(ContactConsent)
