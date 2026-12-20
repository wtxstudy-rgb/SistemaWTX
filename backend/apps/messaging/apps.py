import sys

from django.apps import AppConfig


class MessagingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.messaging"
    verbose_name = "Mensagens"

    def ready(self):
        # Sob o Gunicorn a fila de e-mail/SMS começa a ser consumida no boot, como a fila de IA.
        # Em comandos (migrate, test...) nada é iniciado.
        from django.conf import settings

        if "gunicorn" in sys.argv[0] and settings.MESSAGING.get("BACKGROUND_WORKER", True):
            from . import worker

            worker.ensure_started()
