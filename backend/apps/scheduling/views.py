from datetime import date, datetime, timedelta

from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.audit import log_action
from apps.core.mixins import ProtectedDeleteMixin, RoleActionsMixin, TenantScopedMixin
from apps.core.pagination import LargePagination
from apps.core.params import int_param
from apps.core.permissions import IsAnyCompanyMember, plan_feature

from .models import Appointment, Professional, Service, WorkingHours
from .serializers import (
    AppointmentSerializer,
    ProfessionalSerializer,
    ServiceSerializer,
    StatusSerializer,
    WorkingHoursSerializer,
)
from .services import available_slots, check_transition

FEATURE = "scheduling"


def local_midnight(day):
    return timezone.make_aware(datetime.combine(day, datetime.min.time()), timezone.get_current_timezone())


def parse_date(value, field="date"):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValidationError({field: "Use o formato AAAA-MM-DD."})


class ConfigViewSet(RoleActionsMixin, TenantScopedMixin, ProtectedDeleteMixin, viewsets.ModelViewSet):
    """Serviços, profissionais e jornadas: qualquer membro lê; só gerentes e administradores alteram."""

    required_feature = FEATURE
    write_role = "manager"
    pagination_class = None
    protected_message = "Há agendamentos vinculados. Desative o registro em vez de excluí-lo."


class ServiceViewSet(ConfigViewSet):
    serializer_class = ServiceSerializer
    queryset = Service.objects.all()


class ProfessionalViewSet(ConfigViewSet):
    serializer_class = ProfessionalSerializer
    queryset = Professional.objects.prefetch_related("services")


class WorkingHoursViewSet(ConfigViewSet):
    serializer_class = WorkingHoursSerializer
    queryset = WorkingHours.objects.all()

    def get_queryset(self):
        qs = super().get_queryset()
        if (professional := int_param(self.request.query_params, "professional")) is not None:
            qs = qs.filter(professional_id=professional)
        return qs


class AppointmentViewSet(RoleActionsMixin, TenantScopedMixin, viewsets.ModelViewSet):
    serializer_class = AppointmentSerializer
    queryset = Appointment.objects.select_related("contact", "service", "professional")
    required_feature = FEATURE
    pagination_class = LargePagination
    # Cancelar é o caminho normal; excluir o registro fica restrito a gerentes.

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if day := params.get("date"):
            first = last = parse_date(day)
        else:
            first = parse_date(params["from"], "from") if params.get("from") else None
            last = parse_date(params["to"], "to") if params.get("to") else None
        if first:
            qs = qs.filter(start__gte=local_midnight(first))
        if last:
            qs = qs.filter(start__lt=local_midnight(last + timedelta(days=1)))
        if status := params.get("status"):
            qs = qs.filter(status=status)
        for field in ("professional", "contact", "service"):
            if (value := int_param(params, field)) is not None:
                qs = qs.filter(**{f"{field}_id": value})
        return qs

    def perform_create(self, serializer):
        appointment = serializer.save(company=self.request.user.company, created_by=self.request.user)
        log_action("appointment.created", request=self.request, target=appointment)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        """Confirma, cancela, conclui ou marca falta, respeitando as transições permitidas."""
        appointment = self.get_object()
        data = StatusSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        new_status = data.validated_data["status"]
        check_transition(appointment, new_status)
        previous = appointment.status
        appointment.status = new_status
        if new_status == "canceled":
            appointment.cancel_reason = data.validated_data["cancel_reason"]
        appointment.save(update_fields=["status", "cancel_reason", "updated_at"])
        log_action("appointment.status", request=request, target=appointment, from_status=previous, to_status=new_status)
        return Response(self.get_serializer(appointment).data)


class AvailabilityView(APIView):
    """Horários livres para um serviço em um dia, por profissional (considera jornada e agenda atual)."""

    permission_classes = [IsAnyCompanyMember, plan_feature(FEATURE)]

    def get(self, request):
        company = request.user.company
        params = request.query_params
        day = parse_date(params.get("date"))
        try:
            service = Service.objects.for_company(company).get(pk=params.get("service"), is_active=True)
        except (Service.DoesNotExist, ValueError, TypeError):
            raise ValidationError({"service": "Serviço inválido."})
        professionals = Professional.objects.for_company(company).filter(is_active=True, services=service)
        if (professional := int_param(params, "professional")) is not None:
            professionals = professionals.filter(pk=professional)
        return Response(
            {"date": day.isoformat(), "service": service.id, "duration_minutes": service.duration_minutes,
             "professionals": available_slots(service=service, day=day, professionals=list(professionals))}
        )
