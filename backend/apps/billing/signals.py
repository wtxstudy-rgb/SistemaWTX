import logging

from django.db import transaction

log = logging.getLogger(__name__)


def debit_run_tokens(sender, instance, created, **kwargs):
    """Toda chamada de IA registrada (AgentRun) debita a carteira. Falhas aqui nunca derrubam a IA."""
    if not created:
        return
    from .tokens import debit_for_run

    try:
        with transaction.atomic():
            debit_for_run(instance)
    except Exception:
        log.exception("falha ao debitar tokens do run %s", instance.pk)
