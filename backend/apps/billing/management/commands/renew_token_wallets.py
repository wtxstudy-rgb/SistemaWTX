from django.core.management.base import BaseCommand

from apps.accounts.models import Company
from apps.billing import tokens


class Command(BaseCommand):
    help = "Renova as carteiras de tokens vencidas. Opcional: a renovação também acontece sozinha no primeiro uso do ciclo."

    def handle(self, *args, **options):
        n = 0
        for company in Company.objects.filter(subscription__isnull=False):
            tokens.sync(company)
            n += 1
        self.stdout.write(self.style.SUCCESS(f"{n} carteira(s) verificada(s)."))
