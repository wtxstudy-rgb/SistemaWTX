from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

from apps.ai import queue
from apps.ai.models import Execution, ExecutionStatus, Message

from .test_api import send


def _queued_setup(settings):
    settings.AI_RUN_INLINE = False
    settings.CELERY_TASK_ALWAYS_EAGER = False
    settings.AI_EXECUTION_BACKEND = "database"
    settings.AI_BACKGROUND_WORKER = False  # os testes dirigem a fila à mão, sem threads


def test_database_backend_leaves_execution_queued_until_a_worker_runs_it(api, settings):
    _queued_setup(settings)
    r = send(api)
    assert r.status_code == 201 and r.data["execution"]["status"] == "queued"
    ex = Execution.objects.get(pk=r.data["execution"]["id"])
    assert queue.run_one() is True
    ex.refresh_from_db()
    assert ex.status == ExecutionStatus.COMPLETED and ex.attempts == 1 and ex.heartbeat_at is not None
    assert Message.objects.filter(execution=ex, role="assistant").exists()
    assert queue.run_one() is False  # fila vazia
    assert api.get(f"/api/ai/executions/{ex.pk}/").data["status"] == "completed"


def test_claim_is_exclusive(api, settings):
    _queued_setup(settings)
    send(api)
    first = queue.claim_next()
    assert first is not None and first.status == ExecutionStatus.RUNNING
    assert queue.claim_next() is None  # já reivindicada: nenhum outro worker a pega


def test_claim_compare_and_set_loses_when_someone_else_won(api, settings):
    _queued_setup(settings)
    r = send(api)
    pk = r.data["execution"]["id"]
    # simula outro processo que reivindicou entre a consulta e o UPDATE
    Execution.objects.filter(pk=pk).update(status=ExecutionStatus.RUNNING)
    assert queue.claim_next() is None
    assert Execution.objects.get(pk=pk).attempts == 0


def test_canceled_execution_is_never_claimed(api, settings):
    _queued_setup(settings)
    pk = send(api).data["execution"]["id"]
    assert api.post(f"/api/ai/executions/{pk}/cancel/").status_code == 200
    assert queue.claim_next() is None
    assert Execution.objects.get(pk=pk).status == ExecutionStatus.CANCELED


def test_fifo_order(api, settings, company):
    _queued_setup(settings)
    a = send(api).data["execution"]["id"]
    Execution.objects.filter(pk=a).update(status=ExecutionStatus.COMPLETED)  # libera nova mensagem na conversa
    b = send(api).data["execution"]["id"]
    older = Execution.objects.create(
        company=company, conversation_id=Execution.objects.get(pk=b).conversation_id, user=Execution.objects.get(pk=b).user,
        mode="quick", question="mais antiga", status=ExecutionStatus.QUEUED,
    )
    Execution.objects.filter(pk=older.pk).update(created_at=timezone.now() - timedelta(hours=1))
    assert queue.claim_next().pk == older.pk
    assert queue.claim_next().pk == b


def test_stale_running_execution_is_failed_not_rerun(api, settings):
    _queued_setup(settings)
    pk = send(api).data["execution"]["id"]
    queue.claim_next()
    Execution.objects.filter(pk=pk).update(heartbeat_at=timezone.now() - timedelta(seconds=settings.AI_STALE_SECONDS + 5))
    assert queue.recover_stale() == 1
    ex = Execution.objects.get(pk=pk)
    assert ex.status == ExecutionStatus.FAILED and "reiniciado" in ex.error and ex.finished_at
    assert ex.attempts == 1 and queue.claim_next() is None  # não reexecuta (evita cobrar tokens duas vezes)


def test_recent_heartbeat_and_inline_runs_are_not_touched(api, settings):
    _queued_setup(settings)
    pk = send(api).data["execution"]["id"]
    queue.claim_next()
    assert queue.recover_stale() == 0  # batimento recente
    Execution.objects.filter(pk=pk).update(heartbeat_at=None, started_at=timezone.now() - timedelta(hours=2))
    assert queue.recover_stale() == 0  # execuções inline não têm batimento e não são tocadas
    assert Execution.objects.get(pk=pk).status == ExecutionStatus.RUNNING


def test_run_ai_worker_once_drains_queue(api, settings):
    _queued_setup(settings)
    pks = [send(api).data["execution"]["id"]]
    Execution.objects.filter(pk=pks[0]).update(status=ExecutionStatus.COMPLETED)
    pks.append(send(api, conversation=Execution.objects.get(pk=pks[0]).conversation_id).data["execution"]["id"])
    call_command("run_ai_worker", "--once")
    assert Execution.objects.get(pk=pks[1]).status == ExecutionStatus.COMPLETED


def test_unexpected_orchestrator_crash_marks_failed(api, settings, monkeypatch):
    _queued_setup(settings)
    pk = send(api).data["execution"]["id"]

    class Boom:
        def __init__(self, *a, **k):
            raise RuntimeError("defeito")

    monkeypatch.setattr(queue, "Orchestrator", Boom)
    queue.run_one()
    ex = Execution.objects.get(pk=pk)
    assert ex.status == ExecutionStatus.FAILED and ex.error


import os  # noqa: E402
import threading  # noqa: E402

import pytest  # noqa: E402


@pytest.mark.skipif(
    "sqlite" in os.environ.get("DATABASE_URL", "sqlite"),
    reason="SQLite trava a tabela sob escrita concorrente; este teste só vale em PostgreSQL (como em produção).",
)
@pytest.mark.django_db(transaction=True)
def test_concurrent_workers_never_run_the_same_execution(settings, monkeypatch):
    """Vários workers disputando a fila: cada execução é reivindicada exatamente uma vez."""
    from django.db import connection

    from apps.accounts.models import Role
    from apps.core.testing import make_company, make_user

    _queued_setup(settings)
    company = make_company("Disputa", plan="enterprise")
    user = make_user(company, "u@disputa.test", Role.ADMIN)
    from apps.ai.models import Conversation

    ids = []
    for i in range(6):
        conv = Conversation.objects.create(company=company, user=user, title=f"c{i}")
        ids.append(Execution.objects.create(company=company, conversation=conv, user=user, mode="quick", question="q").pk)

    runs: list[int] = []
    lock = threading.Lock()

    class Fake:
        def __init__(self, execution):
            self.execution = execution

        def run(self):
            with lock:
                runs.append(self.execution.pk)
            Execution.objects.filter(pk=self.execution.pk).update(status=ExecutionStatus.COMPLETED)

    monkeypatch.setattr(queue, "Orchestrator", Fake)
    errors = []

    def work():
        try:
            while queue.run_one():
                pass
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=work) for _ in range(4)]
    [t.start() for t in threads]
    [t.join(timeout=60) for t in threads]
    assert not errors, errors
    assert sorted(runs) == sorted(ids)  # todas rodaram, nenhuma duas vezes
    assert set(Execution.objects.filter(pk__in=ids).values_list("attempts", flat=True)) == {1}
