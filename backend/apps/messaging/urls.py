from django.urls import path
from rest_framework.routers import DefaultRouter

from . import public_views
from .views import AudienceViewSet, CampaignViewSet, MessageViewSet, SendView, TemplateViewSet, status_view

router = DefaultRouter()
router.register("templates", TemplateViewSet, basename="messaging-template")
router.register("campaigns", CampaignViewSet, basename="messaging-campaign")
router.register("messages", MessageViewSet, basename="messaging-message")
router.register("audience", AudienceViewSet, basename="messaging-audience")
router.register("send", SendView, basename="messaging-send")

urlpatterns = [
    path("status/", status_view, name="messaging-status"),
    path("unsubscribe/<str:token>/", public_views.unsubscribe, name="messaging-unsubscribe"),
    *router.urls,
]
