from django.urls import path
from rest_framework.routers import DefaultRouter
from .views import KnowledgeDocumentViewSet, KnowledgeChunkViewSet, AutomationRuleViewSet, AutomationRunViewSet, ConversationViewSet, MessageViewSet, KnowledgeSearchView, BusinessMetricsView, WhatsAppWebhookView

router = DefaultRouter()
router.register("knowledge/documents", KnowledgeDocumentViewSet, basename="phase4-knowledge-document")
router.register("knowledge/chunks", KnowledgeChunkViewSet, basename="phase4-knowledge-chunk")
router.register("automation/rules", AutomationRuleViewSet, basename="phase4-automation-rule")
router.register("automation/runs", AutomationRunViewSet, basename="phase4-automation-run")
router.register("conversations", ConversationViewSet, basename="phase4-conversation")
router.register("messages", MessageViewSet, basename="phase4-message")
urlpatterns = [path("knowledge/search/", KnowledgeSearchView.as_view(), name="phase4-knowledge-search"), path("bi/metrics/", BusinessMetricsView.as_view(), name="phase4-bi-metrics"), path("integrations/whatsapp/webhook/", WhatsAppWebhookView.as_view(), name="phase4-whatsapp-webhook"), *router.urls]
