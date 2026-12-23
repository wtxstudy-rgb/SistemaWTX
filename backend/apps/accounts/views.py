import hashlib
import logging

from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core import signing
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import status, viewsets
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.core.audit import client_ip, log_action
from apps.billing.services import start_trial
from apps.core.permissions import EmailVerified, IsCompanyAdmin

from . import google_auth, lockout, mfa
from .email_verification import read_token, send_verification_email
from .models import Company, Role, User
from .session_cookie import (
    apply_to_response,
    clear_refresh_cookie,
    cookie_value,
    revoke_user_sessions,
    wants_cookie,
)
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
        email = str(request.data.get("email", "")).strip().lower()[:254]
        wait = lockout.seconds_locked(email) if email else 0
        if wait:
            log_action("auth.login_locked", request=request, email=_masked_email(email))
            return Response({"detail": lockout.message(wait), "code": "account_locked"}, status=429, headers={"Retry-After": str(wait)})
        try:
            response = super().post(request, *args, **kwargs)
        except AuthenticationFailed:
            self._register_failure(request)
            raise
        if response.status_code == 200 and isinstance(response.data, dict) and response.data.get("mfa_required"):
            lockout.clear(email)  # senha correta; a verificação em duas etapas tem contador e bloqueio próprios
            return response
        if response.status_code == 200:
            lockout.clear(email)
            user = User.objects.filter(email=str(request.data.get("email", "")).lower()).first()
            log_action("auth.login", request=request, user=user)
            apply_to_response(request, response)
        return response

    FAILURE_ALERT_THRESHOLD = 5   # falhas seguidas no mesmo e-mail...
    FAILURE_WINDOW_SECONDS = 900  # ...dentro de 15 minutos geram alerta

    def _register_failure(self, request):
        """Registra a tentativa errada (e-mail mascarado e IP, nunca a senha) e alerta quando se repete."""
        email = str(request.data.get("email", "")).strip().lower()[:254]
        shown = _masked_email(email)
        log_action("auth.login_failed", request=request, email=shown)
        count = lockout.register_failure(email)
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
        send_verification_email(user)  # não derruba o cadastro se o envio falhar: a pessoa pode pedir o reenvio
        refresh = RefreshToken.for_user(user)
        refresh["role"] = user.role
        refresh["company_id"] = user.company_id
        response = Response(
            {"access": str(refresh.access_token), "refresh": str(refresh), "user": UserSerializer(user).data},
            status=status.HTTP_201_CREATED,
        )
        apply_to_response(request, response)
        return response


class GoogleConfigView(APIView):
    """Client ID público para o frontend desenhar o botão do Google (ou null se o recurso não estiver ligado)."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"client_id": settings.GOOGLE_CLIENT_ID or None})


class GoogleLoginView(APIView):
    """Entra (ou cria a conta) com o token do botão "Entrar com Google".

    Regras de segurança:
    - o Google precisa ter confirmado o e-mail;
    - conta existente só é vinculada se o e-mail dela já foi confirmado aqui (senão, quem cadastrou o e-mail de outra pessoa
      com uma senha conhecida continuaria dentro da conta depois que a dona entrasse pelo Google);
    - depois de vinculada, a conta é reconhecida pelo identificador do Google (`sub`), não só pelo e-mail;
    - super administradores da plataforma entram só com senha.
    """

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @staticmethod
    def _refuse(message, code=403):
        return Response({"detail": message}, status=code)

    def post(self, request):
        if not settings.GOOGLE_CLIENT_ID:
            return self._refuse("O login com Google não está disponível.", 503)
        credential = request.data.get("credential")
        if not isinstance(credential, str) or not credential or len(credential) > 4096:
            return self._refuse("Não foi possível validar o login com Google. Tente de novo.", 400)
        try:
            claims = google_auth.verify_credential(credential)
        except google_auth.GoogleUnavailable:
            return self._refuse("Não foi possível falar com o Google agora. Tente de novo em instantes.", 503)
        except google_auth.InvalidGoogleToken:
            log_action("auth.google_login_failed", request=request)
            return self._refuse("Não foi possível validar o login com Google. Tente de novo.", 400)

        email = str(claims.get("email") or "").strip().lower()
        if not email or claims.get("email_verified") not in (True, "true"):
            return self._refuse("O Google não confirmou o e-mail desta conta.", 400)
        sub = str(claims["sub"])

        created = False
        user = User.objects.select_related("company").filter(google_sub=sub).first()
        if user is None:
            user = User.objects.select_related("company").filter(email=email).first()
            if user is None:
                if request.data.get("accept_terms") is not True:
                    return Response(
                        {
                            "detail": "Ainda não existe conta com este e-mail. Para criar uma, use \"Criar conta\" e marque que "
                            "aceita os Termos de Uso e a Política de Privacidade.",
                            "code": "terms_required",
                        },
                        status=400,
                    )
                user = self._create_account(request, claims, email, sub)
                created = True
            else:
                if user.google_sub and user.google_sub != sub:
                    return self._refuse("Este e-mail já está vinculado a outra conta Google.")
                if not user.email_verified and not user.is_platform_admin:
                    return self._refuse(
                        "Já existe uma conta com este e-mail que ainda não foi confirmada. Abra o link de confirmação que "
                        "enviamos por e-mail ou use \"Esqueci minha senha\" e depois entre."
                    )
        if user.is_platform_admin:
            return self._refuse("Esta conta entra apenas com e-mail e senha.")
        if not user.is_active or (user.company_id and not user.company.is_active):
            return self._refuse("Esta conta está desativada ou suspensa.")
        if user.google_sub != sub:
            user.google_sub = sub
            user.save(update_fields=["google_sub"])
            log_action("auth.google_linked", request=request, user=user, company=user.company)

        if user.totp_enabled:
            return Response({"mfa_required": True, "mfa_token": mfa.make_login_token(user)})

        refresh = LoginSerializer.get_token(user)
        response = Response(
            {"access": str(refresh.access_token), "refresh": str(refresh), "user": UserSerializer(user).data, "created": created},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
        if not created:
            log_action("auth.login", request=request, user=user, method="google")
        apply_to_response(request, response)
        return response

    @staticmethod
    @transaction.atomic
    def _create_account(request, claims, email, sub):
        name = str(request.data.get("company_name") or "").strip()[:150]
        name = name or str(claims.get("name") or "").strip()[:150] or email.split("@")[0]
        company = Company.objects.create(name=name, slug=Company.unique_slug(name))
        user = User.objects.create_user(
            email=email,
            password=None,  # sem senha: entra pelo Google (e pode definir uma depois em "Esqueci minha senha")
            first_name=str(claims.get("given_name") or "")[:150],
            last_name=str(claims.get("family_name") or "")[:150],
            company=company,
            role=Role.ADMIN,
            email_verified=True,  # o próprio Google confirmou que o e-mail é dessa pessoa
            google_sub=sub,
        )
        user.accept_terms()
        start_trial(company)
        log_action("company.registered", request=request, user=user, company=company, target=company, method="google")
        return user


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
        revoke_user_sessions(user)
        log_action("auth.password_reset", user=user, company=user.company)
        return Response({"detail": "Senha redefinida com sucesso. Faça login novamente."}, status=200)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = request.data.get("refresh", "") or cookie_value(request)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        if wants_cookie(request):
            clear_refresh_cookie(response)
        try:
            RefreshToken(token).blacklist()
        except TokenError:
            bad = Response({"detail": "Token inválido."}, status=status.HTTP_400_BAD_REQUEST)
            if wants_cookie(request):
                clear_refresh_cookie(bad)
            return bad
        log_action("auth.logout", request=request)
        return response


class RefreshView(TokenRefreshView):
    """Renova o access token. Aceita o refresh no corpo (clientes antigos) ou no cookie HttpOnly (cabeçalho X-WTX-Session)."""

    def post(self, request, *args, **kwargs):
        if not request.data.get("refresh") and cookie_value(request):
            request._full_data = {**request.data, "refresh": cookie_value(request)}
        try:
            response = super().post(request, *args, **kwargs)
        except (TokenError, InvalidToken):
            response = Response({"detail": "Sessão expirada. Faça login novamente."}, status=status.HTTP_401_UNAUTHORIZED)
            if wants_cookie(request):
                clear_refresh_cookie(response)
            return response
        if response.status_code == 200:
            # Devolve o usuário junto: ao recarregar a página o frontend não precisa de uma segunda chamada (/auth/me/).
            user_id = AccessToken(response.data["access"]).get(api_settings.USER_ID_CLAIM)
            user = User.objects.select_related("company").filter(pk=user_id).first()
            if user is not None:
                response.data["user"] = UserSerializer(user).data
            apply_to_response(request, response)
        return response


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class AcceptTermsView(APIView):
    """Registra o aceite da versão vigente dos Termos e da Política (para contas antigas ou quando o texto mudar)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.data.get("accept") is not True:
            return Response({"detail": "Marque que aceita os Termos de Uso e a Política de Privacidade."}, status=400)
        request.user.accept_terms()
        log_action("auth.terms_accepted", request=request, user=request.user, company=request.user.company, version=request.user.terms_version)
        return Response(UserSerializer(request.user).data)


class VerifyEmailView(APIView):
    """Confirma o e-mail pelo link recebido. Público: quem abre o link pode nem estar logado neste navegador."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "email_verify"

    def post(self, request):
        token = request.data.get("token", "")
        invalid = Response(
            {"detail": "Link inválido ou expirado. Entre na sua conta e peça um novo e-mail de confirmação."}, status=400
        )
        if not isinstance(token, str) or not token:
            return invalid
        try:
            data = read_token(token)
        except signing.BadSignature:
            return invalid
        user = User.objects.filter(pk=data["uid"], is_active=True).first()
        if user is None or user.email != data["email"]:  # conta removida ou e-mail trocado depois do envio
            return invalid
        if not user.email_verified:
            user.email_verified = True
            user.save(update_fields=["email_verified"])
            log_action("auth.email_verified", request=request, user=user, company=user.company)
        return Response({"detail": "E-mail confirmado. Todos os recursos da sua conta estão liberados."})


class ResendVerificationView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "email_resend"

    def post(self, request):
        user = request.user
        if user.email_verified:
            return Response({"detail": "Seu e-mail já está confirmado."})
        if not send_verification_email(user):
            return Response({"detail": "Não foi possível enviar o e-mail agora. Tente de novo em alguns minutos."}, status=503)
        log_action("auth.email_verification_sent", request=request)
        return Response({"detail": "Enviamos um novo link de confirmação. Confira também a caixa de spam."})


class CompanyUserViewSet(viewsets.ModelViewSet):
    """Usuários da própria empresa. Apenas administradores da empresa."""

    serializer_class = CompanyUserSerializer
    permission_classes = [IsCompanyAdmin]
    queryset = User.objects.all()

    def get_permissions(self):
        permissions = [IsCompanyAdmin()]
        if self.action == "create":
            permissions.append(EmailVerified())  # convidar pessoas exige o e-mail do próprio administrador confirmado
        return permissions

    def get_queryset(self):
        return User.objects.filter(company=self.request.user.company).order_by("email")

    def perform_create(self, serializer):
        user = serializer.save(company=self.request.user.company)
        log_action("user.created", request=self.request, target=user, role=user.role)

    def perform_update(self, serializer):
        previous_email = serializer.instance.email
        user = serializer.save()
        if user.email != previous_email:
            send_verification_email(user)
        log_action("user.updated", request=self.request, target=user, role=user.role, is_active=user.is_active)

    def perform_destroy(self, instance):
        # Nunca apaga fisicamente: desativa, preservando histórico e auditoria.
        if instance.pk == self.request.user.pk:
            from rest_framework.exceptions import ValidationError

            raise ValidationError("Você não pode desativar a própria conta.")
        instance.is_active = False
        instance.save(update_fields=["is_active"])
        revoke_user_sessions(instance)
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


# ---------------------------------------------------------------- verificação em duas etapas

class MfaLoginView(APIView):
    """Segundo passo do login: troca o `mfa_token` (emitido após a senha ou o Google) + código por tokens de sessão."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        invalid = Response({"detail": "A verificação expirou. Entre novamente."}, status=401)
        parsed = mfa.read_login_token(request.data.get("mfa_token"))
        if parsed is None:
            return invalid
        user_id, password_tail = parsed
        user = User.objects.select_related("company").filter(pk=user_id, is_active=True).first()
        if user is None or user.password[-12:] != password_tail or not user.totp_enabled:
            return invalid
        if user.company_id and not user.company.is_active:
            return Response({"detail": "A conta da empresa está suspensa."}, status=401)
        wait = lockout.seconds_locked(user.email, "mfa")
        if wait:
            return Response({"detail": lockout.message(wait), "code": "account_locked"}, status=429, headers={"Retry-After": str(wait)})
        if not mfa.verify_any(user, request.data.get("code")):
            lockout.register_failure(user.email, "mfa")
            log_action("auth.mfa_failed", request=request, user=user, company=user.company)
            return Response({"detail": "Código inválido. Confira o aplicativo autenticador ou use um código de recuperação.", "code": "mfa_invalid"}, status=401)
        lockout.clear(user.email, "mfa")
        refresh = LoginSerializer.get_token(user)
        response = Response({"access": str(refresh.access_token), "refresh": str(refresh), "user": UserSerializer(user).data})
        log_action("auth.login", request=request, user=user, company=user.company, method="mfa")
        apply_to_response(request, response)
        return response


class _MfaManageView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @staticmethod
    def _password_ok(request) -> bool:
        password = request.data.get("password")
        return isinstance(password, str) and bool(password) and request.user.check_password(password)

    def _guard(self, request):
        """Confirma a senha atual e respeita o bloqueio de tentativas de código. Devolve uma Response de erro ou None."""
        wait = lockout.seconds_locked(request.user.email, "mfa")
        if wait:
            return Response({"detail": lockout.message(wait), "code": "account_locked"}, status=429, headers={"Retry-After": str(wait)})
        if not self._password_ok(request):
            return Response({"detail": "Senha atual incorreta."}, status=400)
        return None


class MfaSetupView(_MfaManageView):
    """Passo 1: gera o segredo (ainda não vale). Exige a senha, para um acesso roubado não conseguir trancar o dono fora."""

    def post(self, request):
        error = self._guard(request)
        if error:
            return error
        user = request.user
        if user.totp_enabled:
            return Response({"detail": "A verificação em duas etapas já está ligada."}, status=400)
        secret = mfa.new_secret()
        try:
            mfa.set_user_secret(user, secret)
        except ImproperlyConfigured:
            security_log.error("Verificação em duas etapas indisponível: CREDENTIALS_ENCRYPTION_KEY não configurada.")
            return Response({"detail": "A verificação em duas etapas não está disponível no servidor agora."}, status=503)
        user.totp_last_step = 0
        user.save(update_fields=["totp_secret_enc", "totp_last_step"])
        return Response({"secret": secret, "otpauth_uri": mfa.provisioning_uri(secret, user.email)})


class MfaEnableView(_MfaManageView):
    """Passo 2: confirma com um código do aplicativo, liga e devolve os códigos de recuperação (só desta vez)."""

    def post(self, request):
        user = request.user
        wait = lockout.seconds_locked(user.email, "mfa")
        if wait:
            return Response({"detail": lockout.message(wait), "code": "account_locked"}, status=429, headers={"Retry-After": str(wait)})
        if user.totp_enabled or not user.totp_secret_enc:
            return Response({"detail": "Comece a configuração pelo passo 1."}, status=400)
        if not mfa.verify_totp(user, request.data.get("code")):
            lockout.register_failure(user.email, "mfa")
            return Response({"detail": "Código inválido. Confira o aplicativo e tente de novo.", "code": "mfa_invalid"}, status=400)
        codes = mfa.generate_recovery_codes(user)
        user.totp_enabled = True
        user.save(update_fields=["totp_enabled", "recovery_codes"])
        lockout.clear(user.email, "mfa")
        log_action("auth.mfa_enabled", request=request, user=user, company=user.company)
        return Response({"recovery_codes": codes})


class MfaDisableView(_MfaManageView):
    def post(self, request):
        error = self._guard(request)
        if error:
            return error
        user = request.user
        if not user.totp_enabled:
            return Response({"detail": "A verificação em duas etapas não está ligada."}, status=400)
        if not mfa.verify_any(user, request.data.get("code")):
            lockout.register_failure(user.email, "mfa")
            return Response({"detail": "Código inválido.", "code": "mfa_invalid"}, status=400)
        user.totp_enabled = False
        user.totp_secret_enc = ""
        user.totp_last_step = 0
        user.recovery_codes = []
        user.save(update_fields=["totp_enabled", "totp_secret_enc", "totp_last_step", "recovery_codes"])
        lockout.clear(user.email, "mfa")
        log_action("auth.mfa_disabled", request=request, user=user, company=user.company)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MfaRecoveryCodesView(_MfaManageView):
    """Gera um novo conjunto de códigos de recuperação (o anterior deixa de valer). Exige senha e um código."""

    def post(self, request):
        error = self._guard(request)
        if error:
            return error
        user = request.user
        if not user.totp_enabled:
            return Response({"detail": "A verificação em duas etapas não está ligada."}, status=400)
        if not mfa.verify_any(user, request.data.get("code")):
            lockout.register_failure(user.email, "mfa")
            return Response({"detail": "Código inválido.", "code": "mfa_invalid"}, status=400)
        codes = mfa.generate_recovery_codes(user)
        user.save(update_fields=["recovery_codes"])
        log_action("auth.mfa_recovery_regenerated", request=request, user=user, company=user.company)
        return Response({"recovery_codes": codes})
