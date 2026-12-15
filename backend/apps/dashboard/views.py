from datetime import datetime, timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsAnyCompanyMember, plan_feature
from apps.crm.models import Contact, Interaction, Kind, Stage
from apps.phase4.models import Conversation
from apps.scheduling.models import ACTIVE_STATUSES, Appointment, AppointmentStatus

MAX_DAYS = 365


def money(value):
    """Valores monetários sempre com duas casas, independentemente do banco de dados."""
    return f"{Decimal(value or 0):.2f}"


class DashboardView(APIView):
    """Indicadores calculados diretamente do banco, sempre restritos à empresa do usuário.

    Definições:
    - new_leads: contatos cadastrados no período.
    - sales / revenue: contatos movidos para "Venda concluída" no período e a soma do valor do negócio.
    - conversion_rate: dos contatos cadastrados no período, a fração que já virou venda no funil (None sem contatos).
    - appointments: agendamentos não cancelados com início no período, até agora.
    - support_conversations: conversas de atendimento com mensagem no período.
    """

    permission_classes = [IsAnyCompanyMember, plan_feature("dashboard")]

    def get(self, request):
        try:
            days = int(request.query_params.get("days", 30))
        except ValueError:
            raise ValidationError({"days": "Informe um número inteiro."})
        if not 1 <= days <= MAX_DAYS:
            raise ValidationError({"days": f"Use um valor entre 1 e {MAX_DAYS}."})

        company = request.user.company
        tz = timezone.get_current_timezone()
        now = timezone.now()
        today = timezone.localdate()
        first_day = today - timedelta(days=days - 1)
        start = timezone.make_aware(datetime.combine(first_day, datetime.min.time()), tz)

        contacts = Contact.objects.for_company(company)
        created = contacts.filter(created_at__gte=start)
        won = contacts.filter(won_at__gte=start, stage=Stage.WON)

        # Uma única consulta para todos os indicadores de contatos (antes eram seis).
        in_won = Q(won_at__gte=start, stage=Stage.WON)
        c = contacts.aggregate(
            total_contacts=Count("id"),
            total_customers=Count("id", filter=Q(kind=Kind.CUSTOMER)),
            new_leads=Count("id", filter=Q(created_at__gte=start)),
            converted=Count("id", filter=Q(created_at__gte=start, won_at__isnull=False, stage=Stage.WON)),
            sales=Count("id", filter=in_won),
            revenue=Sum("deal_value", filter=in_won),
        )
        created_count = c["new_leads"]

        # E uma só para os dois indicadores de agenda (antes eram duas).
        a = Appointment.objects.for_company(company).aggregate(
            in_period=Count("id", filter=Q(start__gte=start, start__lte=now) & ~Q(status=AppointmentStatus.CANCELED)),
            upcoming=Count("id", filter=Q(start__gt=now, start__lte=now + timedelta(days=7), status__in=ACTIVE_STATUSES)),
        )

        return Response(
            {
                "period": {"days": days, "start": first_day.isoformat(), "end": today.isoformat()},
                "kpis": {
                    "total_customers": c["total_customers"],
                    "total_contacts": c["total_contacts"],
                    "new_leads": created_count,
                    "sales": c["sales"],
                    "revenue": money(c["revenue"]),
                    "appointments": a["in_period"],
                    "upcoming_appointments": a["upcoming"],
                    "conversion_rate": round(c["converted"] / created_count, 4) if created_count else None,
                    "support_conversations": Conversation.objects.for_company(company).filter(last_message_at__gte=start).count(),
                },
                "series": self._series(created, won, first_day, days, tz),
                "pipeline": self._pipeline(contacts),
                "recent_activity": self._recent(company),
            }
        )

    @staticmethod
    def _series(created, won, first_day, days, tz):
        new_by_day = {
            row["day"]: row["n"]
            for row in created.annotate(day=TruncDate("created_at", tzinfo=tz)).values("day").annotate(n=Count("id"))
        }
        sales_by_day = {
            row["day"]: row["n"]
            for row in won.annotate(day=TruncDate("won_at", tzinfo=tz)).values("day").annotate(n=Count("id"))
        }
        series = []
        for offset in range(days):
            day = first_day + timedelta(days=offset)
            series.append({"date": day.isoformat(), "new_leads": new_by_day.get(day, 0), "sales": sales_by_day.get(day, 0)})
        return series

    @staticmethod
    def _pipeline(contacts):
        rows = {r["stage"]: r for r in contacts.values("stage").annotate(count=Count("id"), value=Sum("deal_value"))}
        return [
            {
                "stage": value,
                "label": label,
                "count": rows.get(value, {}).get("count", 0),
                "value": money(rows.get(value, {}).get("value")),
            }
            for value, label in Stage.choices
        ]

    @staticmethod
    def _recent(company):
        events = [
            {
                "type": "interaction",
                "label": i.get_type_display(),
                "contact": i.contact.name,
                "contact_id": i.contact_id,
                "text": i.content[:140],
                "at": i.created_at,
            }
            for i in Interaction.objects.for_company(company).select_related("contact").order_by("-created_at")[:8]
        ]
        events += [
            {
                "type": "contact",
                "label": "Novo contato",
                "contact": c.name,
                "contact_id": c.id,
                "text": "",
                "at": c.created_at,
            }
            for c in Contact.objects.for_company(company).order_by("-created_at")[:8]
        ]
        events.sort(key=lambda e: e["at"], reverse=True)
        return [{**e, "at": e["at"].isoformat()} for e in events[:10]]
