"""Fila de execuções de IA no PostgreSQL.

A própria linha de `Execution` é o item da fila (`status=queued`). Um worker a reivindica com um UPDATE condicional
(compare-and-set): só um processo consegue trocar `queued` por `running`, então nunca há dois workers na mesma execução.
Funciona igual em PostgreSQL e SQLite, sem `SKIP LOCKED`.

Um worker vivo atualiza `heartbeat_at`. Se o servidor cair no meio, o batimento para e `recover_stale` marca a execução
como falha. Ela NÃO é reexecutada: repetir chamadas já feitas cobraria os tokens duas vezes.
"""
import logging
import threading
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections, connection
from django.db.models import F
from django.utils import timezone

from .models import Execution, ExecutionStatus
from .orchestrator import Orchestrator

logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 20
STALE_MESSAGE = "O servidor foi reiniciado durante o processamento. Envie a pergunta novamente."


def claim_next() -> Execution | None:
    """Reivindica a execução mais antiga da fila, de forma atômica. Devolve None se a fila está vazia."""
    candidates = list(
        Execution.objects.filter(status=ExecutionStatus.QUEUED, cancel_requested=False)
        .order_by("created_at", "id").values_list("pk", flat=True)[:5]
    )
    for pk in candidates:
        now = timezone.now()
        claimed = Execution.objects.filter(pk=pk, status=ExecutionStatus.QUEUED).update(
            status=ExecutionStatus.RUNNING, started_at=now, heartbeat_at=now, attempts=F("attempts") + 1, updated_at=now,
        )
        if claimed:
            return Execution.objects.select_related("company", "conversation").get(pk=pk)
    return None


def recover_stale() -> int:
    """Marca como falhas as execuções cujo worker parou de dar sinal de vida. Devolve quantas foram marcadas."""
    limit = timezone.now() - timedelta(seconds=settings.AI_STALE_SECONDS)
    now = timezone.now()
    ids = list(
        Execution.objects.filter(status=ExecutionStatus.RUNNING, heartbeat_at__isnull=False, heartbeat_at__lt=limit)
        .values_list("pk", flat=True)
    )
    count = 0
    for pk in ids:
        count += Execution.objects.filter(pk=pk, status=ExecutionStatus.RUNNING, heartbeat_at__lt=limit).update(
            status=ExecutionStatus.FAILED, error=STALE_MESSAGE, finished_at=now, updated_at=now,
        )
    if count:
        logger.warning("%s execução(ões) de IA interrompida(s) por reinício do servidor.", count)
    return count


def process(execution: Execution) -> None:
    """Roda uma execução já reivindicada, mantendo o batimento enquanto ela durar."""
    stop = threading.Event()

    def beat():
        try:
            while not stop.wait(HEARTBEAT_SECONDS):
                Execution.objects.filter(pk=execution.pk, status=ExecutionStatus.RUNNING).update(heartbeat_at=timezone.now())
        finally:
            connection.close()

    thread = threading.Thread(target=beat, name=f"ai-heartbeat-{execution.pk}", daemon=True)
    thread.start()
    try:
        Orchestrator(execution).run()
    except Exception:  # o orquestrador já trata os erros esperados; isto cobre defeitos inesperados
        logger.exception("Falha ao processar a execução %s", execution.pk)
        Execution.objects.filter(pk=execution.pk, status=ExecutionStatus.RUNNING).update(
            status=ExecutionStatus.FAILED, error="Erro interno ao processar a solicitação.",
            finished_at=timezone.now(), updated_at=timezone.now(),
        )
    finally:
        stop.set()


def run_one() -> bool:
    """Reivindica e processa uma execução. Devolve False se não havia nada na fila."""
    if not connection.in_atomic_block:  # dentro de uma transação (testes) fechar a conexão a destruiria
        close_old_connections()
    execution = claim_next()
    if execution is None:
        return False
    process(execution)
    return True
