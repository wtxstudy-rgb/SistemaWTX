from django.urls import path

from .views import ContextView, HealthView, OnboardingView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("context/", ContextView.as_view(), name="context"),
    path("onboarding/", OnboardingView.as_view(), name="onboarding"),
]
