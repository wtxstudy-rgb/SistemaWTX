import logging

from celery import shared_task
from django.conf import settings

from .models import Execution, ExecutionStatus
from .orchestrator import Orchestrator

logger = logging.getLogger(__name__)


@shared_task(name="ai.run_execution", ignore_result=True, soft_time_limit=600, time_limit=660)
def run_execution(execution_id: int) -> None:
    execution = Execution.objects.select_related("company", "conversation").filter(pk=execution_id).first()
    if execution is not None:
        Orchestrator(execution).run()


def dispatch(execution: Execution) -> None:
    """Entrega a execução ao processamento.

    - `AI_RUN_INLINE`/eager: roda dentro da requisição (testes e desenvolvimento).
    - backend "database": a execução já está `queued` na tabela; basta acordar os workers.
    - backend "celery": envia ao Celery/Redis.
    """
    if settings.AI_RUN_INLINE or settings.CELERY_TASK_ALWAYS_EAGER:
        run_execution(execution.pk)
        return
    if settings.AI_EXECUTION_BACKEND != "celery":
        if settings.AI_BACKGROUND_WORKER:
            from . import worker

            worker.ensure_started()
            worker.wake()
        return
    try:
        run_execution.delay(execution.pk)
    except Exception:  # broker fora do ar: avisa o usuário em vez de deixar a execução presa na fila
        logger.exception("Não foi possível enfileirar a execução %s", execution.pk)
        execution.status = ExecutionStatus.FAILED
        execution.error = "A fila de processamento está indisponível. Tente novamente em instantes."
        execution.save(update_fields=["status", "error", "updated_at"])
