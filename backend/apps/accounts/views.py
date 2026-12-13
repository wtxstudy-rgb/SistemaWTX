import hashlib
import logging

from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import status, viewsets
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.core.audit import client_ip, log_action
from apps.billing.services import start_trial
from apps.core.permissions import IsCompanyAdmin

from .models import User
from .serializers import CompanyUserSerializer, LoginSerializer, RegisterCompanySerializer, UserSerializer


security_log = logging.getLogger("wtx.security")


def _masked_email(value):
    value = str(value or "").strip().lower()[:254]
    if "@" not in value:
        return "[inválido]"
    local, domain = value.rsplit("@", 1)
    return (local[:1] + "***@" + domain[:120]) if local else "***@" + domain[:120]


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        try:
            response = super().post(request, *args, **kwargs)
        except AuthenticationFailed:
            self._register_failure(request)
            raise
        if response.status_code == 200:
            user = User.objects.filter(email=str(request.data.get("email", "")).lower()).first()
            log_action("auth.login", request=request, user=user)
        return response

    FAILURE_ALERT_THRESHOLD = 5   # falhas seguidas no mesmo e-mail...
    FAILURE_WINDOW_SECONDS = 900  # ...dentro de 15 minutos geram alerta

    def _register_failure(self, request):
        """Registra a tentativa errada (e-mail mascarado e IP, nunca a senha) e alerta quando se repete."""
        email = str(request.data.get("email", "")).strip().lower()[:254]
        shown = _masked_email(email)
        log_action("auth.login_failed", request=request, email=shown)
        key = "login_fail:" + hashlib.sha256(email.encode()).hexdigest()[:32]
        cache.add(key, 0, self.FAILURE_WINDOW_SECONDS)
        try:
            count = cache.incr(key)
        except ValueError:
            return
        if count == self.FAILURE_ALERT_THRESHOLD:
            log_action("auth.login_suspicious", request=request, email=shown, failures=count)
            security_log.warning("ALERTA login suspeito: %s falhas seguidas para %s (ip %s)", count, shown, client_ip(request))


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


def _reset_base_url() -> str:
    """URL da página de recuperação. Se não for configurada, usa a primeira origem HTTPS confiável do CORS."""
    explicit = getattr(settings, "PASSWORD_RESET_FRONTEND_URL", "").rstrip("/")
    if explicit:
        return explicit
    for origin in getattr(settings, "CORS_ALLOWED_ORIGINS", []):
        if origin.startswith("https://"):
            return origin.rstrip("/") + "/recuperar-senha"
    return ""


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        email = str(request.data.get("email", "")).strip().lower()[:254]
        # Resposta idêntica para contas existentes/inexistentes evita enumeração de usuários.
        user = User.objects.filter(email=email, is_active=True).first() if email else None
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            base = _reset_base_url()
            if base:
                link = f"{base}#uid={uid}&token={token}"
                try:
                    send_mail(
                        "Redefinição de senha — WTX Intelligence",
                        f"Recebemos uma solicitação para redefinir sua senha. Acesse este link para criar uma nova senha (uso único):\n\n{link}\n\nSe não foi você, ignore esta mensagem.",
                        settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False,
                    )
                except Exception:
                    security_log.exception("Falha ao enviar e-mail de recuperação de senha.")
            else:
                security_log.error("Recuperação de senha sem URL do frontend: defina PASSWORD_RESET_FRONTEND_URL.")
        return Response({"detail": "Se o e-mail estiver cadastrado, você receberá instruções para redefinir a senha."}, status=200)


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        uid = str(request.data.get("uid", ""))
        token = str(request.data.get("token", ""))
        password = request.data.get("password", "")
        if not isinstance(password, str):
            return Response({"password": ["Informe uma senha válida."]}, status=400)
        try:
            user_id = force_str(urlsafe_base64_decode(uid))
            user = User.objects.get(pk=user_id, is_active=True)
        except (TypeError, ValueError, OverflowError, UnicodeDecodeError, User.DoesNotExist):
            user = None
        if not user or not default_token_generator.check_token(user, token):
            return Response({"detail": "Link inválido ou expirado. Solicite uma nova recuperação."}, status=400)
        try:
            password_validation.validate_password(password, user=user)
        except ValidationError as exc:
            return Response({"password": list(exc.messages)}, status=400)
        user.set_password(password)
        user.save(update_fields=["password"])
        # Revoga todas as sessões renováveis anteriores após a troca de senha.
        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
        for outstanding in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=outstanding)
        log_action("auth.password_reset", user=user, company=user.company)
        return Response({"detail": "Senha redefinida com sucesso. Faça login novamente."}, status=200)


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


class EmailTestView(APIView):
    """Super admin: envia um e-mail de teste para o próprio endereço e mostra o motivo se falhar (sem segredos)."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        if not getattr(request.user, "is_platform_admin", False):
            return Response({"detail": "Acesso restrito."}, status=403)
        try:
            send_mail("Teste de e-mail — WTX Intelligence", "Se você recebeu esta mensagem, o envio de e-mail está funcionando.",
                      settings.DEFAULT_FROM_EMAIL, [request.user.email], fail_silently=False)
        except Exception as exc:  # noqa: BLE001 — o motivo é útil ao dono; não contém chaves
            return Response({"ok": False, "detail": f"Falha ao enviar: {exc.__class__.__name__}: {str(exc)[:200]}",
                             "reset_url": bool(_reset_base_url())}, status=200)
        return Response({"ok": True, "detail": f"E-mail de teste enviado para {request.user.email}.", "reset_url": bool(_reset_base_url())})
