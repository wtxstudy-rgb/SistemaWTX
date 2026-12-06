from django.apps import AppConfig


class AssistantConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.assistant"

    def ready(self):
        from corsheaders.signals import check_request_enabled

        from .views import allow_assistant_origin

        check_request_enabled.connect(allow_assistant_origin)
