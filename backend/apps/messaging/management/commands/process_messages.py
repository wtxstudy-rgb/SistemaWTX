import time

from django.core.management.base import BaseCommand

from apps.messaging.services import process_queue


class Command(BaseCommand):
    help = "Envia as mensagens da fila (e-mail e SMS). Sem --once, fica rodando (Background Worker)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="processa um lote e sai (use com Cron Job)")
        parser.add_argument("--interval", type=int, default=10, help="segundos entre lotes")
        parser.add_argument("--batch", type=int, default=50)

    def handle(self, *args, **opts):
        while True:
            counts = process_queue(limit=opts["batch"])
            if any(counts.values()):
                self.stdout.write(str(counts))
            if opts["once"]:
                return
            time.sleep(opts["interval"])
