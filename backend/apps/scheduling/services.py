"""Regras de agenda: jornada, conflitos de horário e cálculo de disponibilidade.

Todos os horários de jornada são interpretados no fuso configurado (America/Sao_Paulo).
"""
from datetime import datetime, timedelta

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import ACTIVE_STATUSES, Appointment, AppointmentStatus, Professional, Service

SLOT_STEP_MINUTES = 30

# Transições permitidas entre status. Agendamentos concluídos, cancelados ou com falta são finais.
TRANSITIONS = {
    AppointmentStatus.SCHEDULED: {
        AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELED,
        AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW,
    },
    AppointmentStatus.CONFIRMED: {
        AppointmentStatus.CANCELED, AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW,
    },
}
# Só se pode concluir ou marcar falta depois que o horário começou.
ONLY_AFTER_START = {AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW}


def _overlapping(professional, start, end, exclude_pk=None):
    qs = Appointment.objects.filter(
        company_id=professional.company_id,
        professional=professional,
        status__in=ACTIVE_STATUSES,
        start__lt=end,
        end__gt=start,
    )
    return qs.exclude(pk=exclude_pk) if exclude_pk else qs


def validate_slot(*, professional: Professional, service: Service, start, exclude_pk=None, require_future=False):
    """Valida o horário e devolve o fim calculado. Levanta ValidationError (400) se for inválido."""
    if not professional.is_active:
        raise ValidationError({"professional": "Profissional inativo."})
    if not service.is_active:
        raise ValidationError({"service": "Serviço inativo."})
    if not professional.services.filter(pk=service.pk).exists():
        raise ValidationError({"service": "Este profissional não realiza o serviço escolhido."})
    if require_future and start < timezone.now() - timedelta(minutes=1):
        raise ValidationError({"start": "O horário já passou."})

    end = start + timedelta(minutes=service.duration_minutes)
    tz = timezone.get_current_timezone()
    local_start, local_end = start.astimezone(tz), end.astimezone(tz)
    if local_start.date() != local_end.date():
        raise ValidationError({"start": "O atendimento não pode atravessar a meia-noite."})

    blocks = professional.working_hours.filter(weekday=local_start.weekday())
    if not any(b.start_time <= local_start.time() and local_end.time() <= b.end_time for b in blocks):
        raise ValidationError({"start": "Horário fora da jornada do profissional."})

    if _overlapping(professional, start, end, exclude_pk).exists():
        raise ValidationError({"start": "O profissional já tem um agendamento neste horário."})
    return end


def available_slots(*, service: Service, day, professionals):
    """Horários livres de `day` (date local) para o serviço, por profissional."""
    tz = timezone.get_current_timezone()
    now = timezone.now()
    duration = timedelta(minutes=service.duration_minutes)
    step = timedelta(minutes=SLOT_STEP_MINUTES)

    result = []
    for professional in professionals:
        busy = list(
            Appointment.objects.filter(
                company_id=professional.company_id,
                professional=professional,
                status__in=ACTIVE_STATUSES,
                start__lt=timezone.make_aware(datetime.combine(day + timedelta(days=1), datetime.min.time()), tz),
                end__gt=timezone.make_aware(datetime.combine(day, datetime.min.time()), tz),
            ).values_list("start", "end")
        )
        slots = []
        for block in professional.working_hours.filter(weekday=day.weekday()):
            cursor = timezone.make_aware(datetime.combine(day, block.start_time), tz)
            block_end = timezone.make_aware(datetime.combine(day, block.end_time), tz)
            while cursor + duration <= block_end:
                end = cursor + duration
                if cursor >= now and not any(b_start < end and b_end > cursor for b_start, b_end in busy):
                    slots.append(cursor.isoformat())
                cursor += step
        result.append({"professional": professional.id, "professional_name": professional.name, "slots": slots})
    return result


def check_transition(appointment, new_status):
    allowed = TRANSITIONS.get(appointment.status, set())
    if new_status not in allowed:
        raise ValidationError(f"Não é possível mudar de '{appointment.status}' para '{new_status}'.")
    if new_status in ONLY_AFTER_START and appointment.start > timezone.now():
        raise ValidationError("O horário ainda não começou.")
