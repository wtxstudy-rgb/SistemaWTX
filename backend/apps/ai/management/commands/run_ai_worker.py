import time

from django.core.management.base import BaseCommand
from django.db import connection

from apps.ai import queue, worker


class Command(BaseCommand):
    help = "Worker dedicado da fila de IA (PostgreSQL). Use em um serviço separado quando o plano permitir."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Processa o que estiver na fila e sai.")

    def handle(self, *args, **options):
        if options["once"]:
            queue.recover_stale()
            done = 0
            while queue.run_one():
                done += 1
            self.stdout.write(f"{done} execução(ões) processada(s).")
            return
        count = worker.ensure_started()
        self.stdout.write(f"Worker de IA ativo com {count} thread(s). Ctrl+C para sair.")
        try:
            while True:
                time.sleep(60)
                connection.close()
        except KeyboardInterrupt:
            self.stdout.write("Encerrando.")
