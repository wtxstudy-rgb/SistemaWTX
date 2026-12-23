from django.contrib.auth import password_validation
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.billing.services import ensure_seat_available

from .models import Company, Role, User


class UserSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True, default=None)
    terms_accepted = serializers.BooleanField(read_only=True)
    mfa_enabled = serializers.BooleanField(source="totp_enabled", read_only=True)

    class Meta:
        model = User
        fields = (
            "id", "email", "first_name", "last_name", "role",
            "company", "company_name", "is_platform_admin", "is_active", "email_verified", "terms_accepted", "mfa_enabled",
        )
        read_only_fields = fields


class LoginSerializer(TokenObtainPairSerializer):
    """Login por e-mail e senha. Bloqueia usuários de empresas suspensas."""

    def validate(self, attrs):
        data = super().validate(attrs)
        user = self.user
        if user.company_id and not user.company.is_active:
            raise AuthenticationFailed("A conta da empresa está suspensa.", "company_suspended")
        if user.totp_enabled:
            # Senha certa, mas falta o segundo fator: nenhum token é emitido até o código ser confirmado.
            from . import mfa

            return {"mfa_required": True, "mfa_token": mfa.make_login_token(user)}
        data["user"] = UserSerializer(user).data
        return data

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["company_id"] = user.company_id
        return token


class RegisterCompanySerializer(serializers.Serializer):
    company_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    accept_terms = serializers.BooleanField(write_only=True)

    def validate_accept_terms(self, value):
        if value is not True:
            raise serializers.ValidationError("Para criar a conta, aceite os Termos de Uso e a Política de Privacidade.")
        return value

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("Já existe uma conta com este e-mail.")
        return value

    def validate(self, attrs):
        password_validation.validate_password(attrs["password"])
        return attrs

    @transaction.atomic
    def create(self, validated):
        company = Company.objects.create(
            name=validated["company_name"], slug=Company.unique_slug(validated["company_name"])
        )
        user = User.objects.create_user(
            email=validated["email"],
            password=validated["password"],
            first_name=validated.get("first_name", ""),
            last_name=validated.get("last_name", ""),
            company=company,
            role=Role.ADMIN,
        )
        user.accept_terms()
        return user


class CompanyUserSerializer(serializers.ModelSerializer):
    """Gestão de usuários pelo administrador da empresa. A empresa nunca vem do cliente."""

    password = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ("id", "email", "first_name", "last_name", "role", "is_active", "password", "email_verified")
        read_only_fields = ("id", "email_verified")

    def validate_role(self, value):
        if value not in Role.values:
            raise serializers.ValidationError("Função inválida.")
        return value

    def validate_email(self, value):
        value = value.lower()
        qs = User.objects.filter(email=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Já existe uma conta com este e-mail.")
        return value

    def validate_password(self, value):
        password_validation.validate_password(value)
        return value

    @transaction.atomic
    def create(self, validated):
        password = validated.pop("password", None)
        if not password:
            raise serializers.ValidationError({"password": "Senha é obrigatória."})
        ensure_seat_available(validated["company"])
        # Quem convida já confirmou o próprio e-mail (a rota exige isso): a pessoa convidada herda essa confiança.
        return User.objects.create_user(password=password, email_verified=True, **validated)

    @transaction.atomic
    def update(self, instance, validated):
        password = validated.pop("password", None)
        loses_admin = instance.role == Role.ADMIN and instance.is_active and (
            validated.get("role", instance.role) != Role.ADMIN or validated.get("is_active", True) is False
        )
        if loses_admin:
            # Trava as linhas dos administradores da empresa para duas alterações simultâneas não zerarem a lista.
            others = list(
                User.objects.select_for_update()
                .filter(company=instance.company, role=Role.ADMIN, is_active=True)
                .exclude(pk=instance.pk)
                .values_list("pk", flat=True)
            )
            if not others:
                raise serializers.ValidationError("A empresa precisa de ao menos um administrador ativo.")
        if validated.get("is_active") and not instance.is_active:
            ensure_seat_available(instance.company)
        if "email" in validated and validated["email"] != instance.email:
            instance.email_verified = False  # endereço novo: precisa provar que é dono dele
        for attr, value in validated.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        if password or not instance.is_active or "role" in validated:
            # Senha trocada, acesso perdido ou papel alterado: as sessões antigas deixam de valer.
            from .session_cookie import revoke_user_sessions

            revoke_user_sessions(instance)
        return instance
