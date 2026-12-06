from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import User
from apps.core.serializers import TenantPrimaryKeyField

from .models import Contact, FollowUpTask, Interaction, Kind, Stage


def display_name(user):
    if user is None:
        return None
    return user.get_full_name().strip() or user.email


class ContactSerializer(serializers.ModelSerializer):
    responsible = TenantPrimaryKeyField(queryset=User.objects.all(), required=False, allow_null=True)
    responsible_name = serializers.SerializerMethodField()
    deal_value = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False)

    class Meta:
        model = Contact
        fields = (
            "id", "name", "email", "phone", "kind", "origin", "stage", "deal_value",
            "responsible", "responsible_name", "notes", "lost_reason",
            "stage_changed_at", "won_at", "created_at",
        )
        # A etapa muda apenas pela ação `move`, que mantém datas e tipo consistentes.
        read_only_fields = ("stage", "lost_reason", "stage_changed_at", "won_at", "created_at")

    def get_responsible_name(self, obj):
        return display_name(obj.responsible)

    def create(self, validated):
        contact = Contact(**validated)
        if contact.kind == Kind.CUSTOMER:
            # Cliente cadastrado diretamente já nasce na coluna final, sem contar como venda do funil.
            contact.stage = Stage.WON
        contact.save()
        return contact


class MoveSerializer(serializers.Serializer):
    stage = serializers.ChoiceField(choices=Stage.choices)
    lost_reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class InteractionSerializer(serializers.ModelSerializer):
    contact = TenantPrimaryKeyField(queryset=Contact.objects.all())
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = Interaction
        fields = ("id", "contact", "type", "content", "author", "author_name", "created_at")
        read_only_fields = ("author", "created_at")

    def get_author_name(self, obj):
        return display_name(obj.author)


class TaskSerializer(serializers.ModelSerializer):
    contact = TenantPrimaryKeyField(queryset=Contact.objects.all())
    assigned_to = TenantPrimaryKeyField(queryset=User.objects.all(), required=False, allow_null=True)
    contact_name = serializers.CharField(source="contact.name", read_only=True)

    class Meta:
        model = FollowUpTask
        fields = ("id", "contact", "contact_name", "title", "due_date", "assigned_to", "done", "done_at", "created_at")
        read_only_fields = ("done_at", "created_at")

    def update(self, instance, validated):
        if "done" in validated and validated["done"] != instance.done:
            instance.done_at = timezone.now() if validated["done"] else None
        return super().update(instance, validated)
