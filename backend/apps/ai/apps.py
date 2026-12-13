import sys

from django.apps import AppConfig


class AiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ai"

    def ready(self):
        # Sob o Gunicorn, já liga os workers da fila no boot: execuções que ficaram `queued` durante um reinício
        # são retomadas sem esperar a próxima requisição. Em comandos (migrate, test...) nada é iniciado.
        from django.conf import settings

        if (
            "gunicorn" in sys.argv[0]
            and settings.AI_EXECUTION_BACKEND == "database"
            and settings.AI_BACKGROUND_WORKER
            and not settings.AI_RUN_INLINE
        ):
            from . import worker

            worker.ensure_started()
