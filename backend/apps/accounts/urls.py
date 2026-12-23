from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .privacy import CompanyDataExportView, DeleteAccountView, MyDataExportView
from .views import (
    AcceptTermsView,
    CompanyUserViewSet,
    GoogleConfigView,
    GoogleLoginView,
    LoginView,
    LogoutView,
    MfaDisableView,
    MfaEnableView,
    MfaLoginView,
    MfaRecoveryCodesView,
    MfaSetupView,
    MeView,
    PasswordResetConfirmView, EmailTestView,
    PasswordResetRequestView,
    RefreshView,
    RegisterCompanyView,
    ResendVerificationView,
    VerifyEmailView,
)

router = DefaultRouter()
router.register("users", CompanyUserViewSet, basename="company-user")

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("login/mfa/", MfaLoginView.as_view(), name="login-mfa"),
    path("mfa/setup/", MfaSetupView.as_view(), name="mfa-setup"),
    path("mfa/enable/", MfaEnableView.as_view(), name="mfa-enable"),
    path("mfa/disable/", MfaDisableView.as_view(), name="mfa-disable"),
    path("mfa/recovery-codes/", MfaRecoveryCodesView.as_view(), name="mfa-recovery"),
    path("refresh/", RefreshView.as_view(), name="token-refresh"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("register/", RegisterCompanyView.as_view(), name="register"),
    path("password-reset/", PasswordResetRequestView.as_view(), name="password-reset"),
    path("email-test/", EmailTestView.as_view(), name="email-test"),
    path("password-reset/confirm/", PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("google/", GoogleLoginView.as_view(), name="google-login"),
    path("google/config/", GoogleConfigView.as_view(), name="google-config"),
    path("verify-email/", VerifyEmailView.as_view(), name="verify-email"),
    path("resend-verification/", ResendVerificationView.as_view(), name="resend-verification"),
    path("accept-terms/", AcceptTermsView.as_view(), name="accept-terms"),
    path("me/export/", MyDataExportView.as_view(), name="me-export"),
    path("me/delete/", DeleteAccountView.as_view(), name="me-delete"),
    path("company/export/", CompanyDataExportView.as_view(), name="company-export"),
    path("me/", MeView.as_view(), name="me"),
    path("", include(router.urls)),
]
