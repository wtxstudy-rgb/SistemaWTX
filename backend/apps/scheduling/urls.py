from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import AppointmentViewSet, AvailabilityView, ProfessionalViewSet, ServiceViewSet, WorkingHoursViewSet

router = DefaultRouter()
router.register("services", ServiceViewSet, basename="service")
router.register("professionals", ProfessionalViewSet, basename="professional")
router.register("working-hours", WorkingHoursViewSet, basename="working-hours")
router.register("appointments", AppointmentViewSet, basename="appointment")

urlpatterns = [path("availability/", AvailabilityView.as_view(), name="availability"), *router.urls]
