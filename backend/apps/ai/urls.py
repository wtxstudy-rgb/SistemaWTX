from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("conversations", views.ConversationViewSet, basename="ai-conversation")
router.register("agents", views.AgentViewSet, basename="ai-agent")

urlpatterns = [
    path("chat/", views.SendView.as_view(), name="ai-chat"),
    path("executions/<int:pk>/", views.ExecutionView.as_view(), name="ai-execution"),
    path("executions/<int:pk>/cancel/", views.ExecutionCancelView.as_view(), name="ai-execution-cancel"),
    path("status/", views.StatusView.as_view(), name="ai-status"),
    path("openrouter/start/", views.OpenRouterStartView.as_view(), name="ai-openrouter-start"),
    path("openrouter/finish/", views.OpenRouterFinishView.as_view(), name="ai-openrouter-finish"),
    path("providers/", views.ProviderListView.as_view(), name="ai-providers"),
    path("providers/<str:code>/", views.ProviderDetailView.as_view(), name="ai-provider"),
    path("providers/<str:code>/test/", views.ProviderTestView.as_view(), name="ai-provider-test"),
    path("settings/", views.SettingsView.as_view(), name="ai-settings"),
    path("usage/", views.UsageView.as_view(), name="ai-usage"),
    path("activity/", views.ActivityView.as_view(), name="ai-activity"),
    *router.urls,
]
