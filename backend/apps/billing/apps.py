from django.apps import AppConfig


class BillingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.billing"

    def ready(self):
        from django.apps import apps
        from django.db.models.signals import post_save

        from . import signals

        post_save.connect(signals.debit_run_tokens, sender=apps.get_model("ai", "AgentRun"), dispatch_uid="wtx_debit_run_tokens")
