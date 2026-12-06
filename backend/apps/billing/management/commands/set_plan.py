from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.accounts.models import Company
from apps.billing.models import Plan, Subscription, SubscriptionStatus
from apps.billing.services import ensure_default_plans


class Command(BaseCommand):
    help = "Define o plano de uma empresa. Uso: manage.py set_plan <slug-da-empresa> <starter|professional|enterprise>"

    def add_arguments(self, parser):
        parser.add_argument("company_slug")
        parser.add_argument("plan_code")
        parser.add_argument("--days", type=int, default=None, help="Validade em dias (padrão: sem vencimento).")

    def handle(self, *args, company_slug, plan_code, days, **options):
        ensure_default_plans()
        try:
            company = Company.objects.get(slug=company_slug)
            plan = Plan.objects.get(code=plan_code)
        except (Company.DoesNotExist, Plan.DoesNotExist) as exc:
            raise CommandError(str(exc))
        end = timezone.now() + timedelta(days=days) if days else None
        Subscription.objects.update_or_create(
            company=company,
            defaults={"plan": plan, "status": SubscriptionStatus.ACTIVE, "current_period_end": end},
        )
        self.stdout.write(self.style.SUCCESS(f"{company.name} agora está no plano {plan.name}."))
