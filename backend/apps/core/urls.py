from django.urls import path

from .views import ContextView, HealthView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("context/", ContextView.as_view(), name="context"),
]
