from rest_framework import status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.core.audit import log_action
from apps.billing.services import start_trial
from apps.core.permissions import IsCompanyAdmin

from .models import User
from .serializers import CompanyUserSerializer, LoginSerializer, RegisterCompanySerializer, UserSerializer


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == 200:
            user = User.objects.filter(email=str(request.data.get("email", "")).lower()).first()
            log_action("auth.login", request=request, user=user)
        return response


class RegisterCompanyView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = RegisterCompanySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        start_trial(user.company)
        log_action("company.registered", request=request, user=user, company=user.company, target=user.company)
        refresh = RefreshToken.for_user(user)
        refresh["role"] = user.role
        refresh["company_id"] = user.company_id
        return Response(
            {"access": str(refresh.access_token), "refresh": str(refresh), "user": UserSerializer(user).data},
            status=status.HTTP_201_CREATED,
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            RefreshToken(request.data.get("refresh", "")).blacklist()
        except TokenError:
            return Response({"detail": "Token inválido."}, status=status.HTTP_400_BAD_REQUEST)
        log_action("auth.logout", request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class CompanyUserViewSet(viewsets.ModelViewSet):
    """Usuários da própria empresa. Apenas administradores da empresa."""

    serializer_class = CompanyUserSerializer
    permission_classes = [IsCompanyAdmin]
    queryset = User.objects.all()

    def get_queryset(self):
        return User.objects.filter(company=self.request.user.company).order_by("email")

    def perform_create(self, serializer):
        user = serializer.save(company=self.request.user.company)
        log_action("user.created", request=self.request, target=user, role=user.role)

    def perform_update(self, serializer):
        user = serializer.save()
        log_action("user.updated", request=self.request, target=user, role=user.role, is_active=user.is_active)

    def perform_destroy(self, instance):
        # Nunca apaga fisicamente: desativa, preservando histórico e auditoria.
        if instance.pk == self.request.user.pk:
            from rest_framework.exceptions import ValidationError

            raise ValidationError("Você não pode desativar a própria conta.")
        instance.is_active = False
        instance.save(update_fields=["is_active"])
        log_action("user.deactivated", request=self.request, target=instance)
