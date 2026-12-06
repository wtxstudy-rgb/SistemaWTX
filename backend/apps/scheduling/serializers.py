from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from apps.core.serializers import TenantPrimaryKeyField
from apps.crm.models import Contact

from .models import ACTIVE_STATUSES, Appointment, Professional, Service, WorkingHours
from .services import validate_slot


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ("id", "name", "duration_minutes", "price", "is_active")


class ProfessionalSerializer(serializers.ModelSerializer):
    services = TenantPrimaryKeyField(queryset=Service.objects.all(), many=True, required=False)

    class Meta:
        model = Professional
        fields = ("id", "name", "email", "phone", "services", "is_active")


class WorkingHoursSerializer(serializers.ModelSerializer):
    professional = TenantPrimaryKeyField(queryset=Professional.objects.all())
    weekday = serializers.IntegerField(min_value=0, max_value=6)

    class Meta:
        model = WorkingHours
        fields = ("id", "professional", "weekday", "start_time", "end_time")

    def validate(self, attrs):
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start >= end:
            raise ValidationError({"end_time": "O fim precisa ser depois do início."})
        professional = attrs.get("professional", getattr(self.instance, "professional", None))
        weekday = attrs.get("weekday", getattr(self.instance, "weekday", None))
        overlap = WorkingHours.objects.filter(
            professional=professional, weekday=weekday, start_time__lt=end, end_time__gt=start
        )
        if self.instance:
            overlap = overlap.exclude(pk=self.instance.pk)
        if overlap.exists():
            raise ValidationError("Este bloco se sobrepõe a outro do mesmo dia.")
        return attrs


class AppointmentSerializer(serializers.ModelSerializer):
    contact = TenantPrimaryKeyField(queryset=Contact.objects.all(), required=False, allow_null=True)
    service = TenantPrimaryKeyField(queryset=Service.objects.all())
    professional = TenantPrimaryKeyField(queryset=Professional.objects.all())
    contact_name = serializers.CharField(source="contact.name", read_only=True, default=None)
    service_name = serializers.CharField(source="service.name", read_only=True)
    professional_name = serializers.CharField(source="professional.name", read_only=True)

    class Meta:
        model = Appointment
        fields = (
            "id", "contact", "contact_name", "service", "service_name", "professional", "professional_name",
            "start", "end", "status", "notes", "cancel_reason", "created_at",
        )
        # O fim vem da duração do serviço; o status só muda pela ação `status`.
        read_only_fields = ("end", "status", "cancel_reason", "created_at")

    def create(self, validated):
        professional = validated["professional"]
        with transaction.atomic():
            # Trava o profissional para que duas reservas simultâneas não ocupem o mesmo horário.
            Professional.objects.select_for_update().get(pk=professional.pk)
            end = validate_slot(
                professional=professional, service=validated["service"], start=validated["start"],
                require_future=True,
            )
            return Appointment.objects.create(end=end, **validated)

    def update(self, instance, validated):
        if instance.status not in ACTIVE_STATUSES:
            raise ValidationError("Só é possível alterar agendamentos ativos.")
        professional = validated.get("professional", instance.professional)
        service = validated.get("service", instance.service)
        start = validated.get("start", instance.start)
        with transaction.atomic():
            Professional.objects.select_for_update().get(pk=professional.pk)
            instance.end = validate_slot(
                professional=professional, service=service, start=start,
                exclude_pk=instance.pk, require_future="start" in validated and start != instance.start,
            )
            return super().update(instance, validated)


class StatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["confirmed", "canceled", "completed", "no_show"])
    cancel_reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
