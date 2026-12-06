from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import BillingSummaryView, BillingWebhookView, CancelSubscriptionView, CheckoutView, MercadoPagoWebhookView, MySubscriptionView, PlanViewSet, PlatformBillingView

router = DefaultRouter()
router.register("plans", PlanViewSet, basename="plan")

urlpatterns = [
    path("subscription/", MySubscriptionView.as_view(), name="my-subscription"),
    path("summary/", BillingSummaryView.as_view(), name="billing-summary"),
    path("platform/", PlatformBillingView.as_view(), name="platform-billing"),
    path("checkout/", CheckoutView.as_view(), name="billing-checkout"),
    path("cancel/", CancelSubscriptionView.as_view(), name="billing-cancel"),
    path("mercadopago/webhook/", MercadoPagoWebhookView.as_view(), name="mercadopago-webhook"),
    path("webhook/", BillingWebhookView.as_view(), name="billing-webhook"),
    path("", include(router.urls)),
]
