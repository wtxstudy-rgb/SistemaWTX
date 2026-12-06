from django.contrib import admin

from .models import Contact, FollowUpTask, Interaction


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ("name", "company", "kind", "stage", "deal_value", "created_at")
    list_filter = ("kind", "stage", "origin")
    search_fields = ("name", "email", "phone")


admin.site.register(Interaction)
admin.site.register(FollowUpTask)
