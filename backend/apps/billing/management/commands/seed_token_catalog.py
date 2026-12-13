from django.core.management.base import BaseCommand

from apps.billing.tokens import seed_catalog


class Command(BaseCommand):
    help = "Cria planos, pacotes de tokens e pesos padrão (PLANOS.md). Use --overwrite-plans para reaplicar preços/limites aos planos existentes."

    def add_arguments(self, parser):
        parser.add_argument("--overwrite-plans", action="store_true")

    def handle(self, *args, overwrite_plans, **options):
        seed_catalog(overwrite_plans=overwrite_plans)
        self.stdout.write(self.style.SUCCESS("Catálogo de planos e pacotes atualizado."))
