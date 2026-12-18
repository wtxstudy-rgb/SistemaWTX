"""Thread que consome a fila de mensagens dentro do processo web (ou pelo comando `process_messages`)."""
import logging
import threading
import time

from django.db import connection

logger = logging.getLogger(__name__)

POLL_SECONDS = 10.0
_lock = threading.Lock()
_thread = None


def _loop() -> None:
    from .services import process_queue

    while True:
        try:
            counts = process_queue()
            if not any(counts.values()):
                connection.close()  # fila vazia: não segura conexão com o banco
                time.sleep(POLL_SECONDS)
        except Exception:
            logger.exception("Erro no worker de mensagens; tentando de novo em instantes.")
            try:
                connection.close()
            except Exception:
                pass
            time.sleep(15)


def ensure_started() -> bool:
    global _thread
    with _lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_loop, name="messaging-worker", daemon=True)
            _thread.start()
        return True
