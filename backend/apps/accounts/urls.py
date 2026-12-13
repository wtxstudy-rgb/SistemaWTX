from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    CompanyUserViewSet,
    LoginView,
    LogoutView,
    MeView,
    PasswordResetConfirmView, EmailTestView,
    PasswordResetRequestView,
    RegisterCompanyView,
)

router = DefaultRouter()
router.register("users", CompanyUserViewSet, basename="company-user")

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("register/", RegisterCompanyView.as_view(), name="register"),
    path("password-reset/", PasswordResetRequestView.as_view(), name="password-reset"),
    path("email-test/", EmailTestView.as_view(), name="email-test"),
    path("password-reset/confirm/", PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("me/", MeView.as_view(), name="me"),
    path("", include(router.urls)),
]
