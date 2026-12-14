"""Threads de worker que consomem a fila de execuções dentro do processo web (ou do comando `run_ai_worker`)."""
import logging
import threading
import time

from django.conf import settings
from django.db import connection

from . import queue

logger = logging.getLogger(__name__)

POLL_SECONDS = 2.0
RECOVER_EVERY = 30.0

_lock = threading.Lock()
_threads: list[threading.Thread] = []
_wake = threading.Event()


def wake() -> None:
    """Avisa os workers que há trabalho novo (sem isso eles descobrem no próximo ciclo de consulta)."""
    _wake.set()


def _loop() -> None:
    last_recover = 0.0
    while True:
        try:
            if time.monotonic() - last_recover > RECOVER_EVERY:
                queue.recover_stale()
                last_recover = time.monotonic()
            if queue.run_one():
                continue
            connection.close()  # fila vazia: não segura conexão com o banco enquanto espera
            _wake.wait(POLL_SECONDS)
            _wake.clear()
        except Exception:
            logger.exception("Erro no worker de IA; tentando de novo em instantes.")
            try:
                connection.close()
            except Exception:
                pass
            time.sleep(3)


def ensure_started() -> int:
    """Inicia (uma única vez por processo) as threads de worker. Devolve quantas estão ativas."""
    with _lock:
        _threads[:] = [t for t in _threads if t.is_alive()]
        for index in range(len(_threads), max(1, settings.AI_WORKER_THREADS)):
            thread = threading.Thread(target=_loop, name=f"ai-worker-{index}", daemon=True)
            thread.start()
            _threads.append(thread)
        return len(_threads)
