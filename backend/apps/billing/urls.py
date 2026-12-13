from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .token_views import CouponRedeemView, IntelligenceChatView, IntelligenceExportView, IntelligenceGoalView, IntelligenceView, PlatformTokenAdjustView, TokenCatalogView, TokenPurchaseView, TokenTransactionsView, TokenWalletView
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
    path("tokens/wallet/", TokenWalletView.as_view(), name="token-wallet"),
    path("tokens/transactions/", TokenTransactionsView.as_view(), name="token-transactions"),
    path("tokens/catalog/", TokenCatalogView.as_view(), name="token-catalog"),
    path("coupons/redeem/", CouponRedeemView.as_view(), name="coupon-redeem"),
    path("tokens/purchase/", TokenPurchaseView.as_view(), name="token-purchase"),
    path("platform/intelligence/", IntelligenceView.as_view(), name="platform-intelligence"),
    path("platform/intelligence/goals/", IntelligenceGoalView.as_view(), name="platform-intelligence-goals"),
    path("platform/intelligence/export/", IntelligenceExportView.as_view(), name="platform-intelligence-export"),
    path("platform/intelligence/chat/", IntelligenceChatView.as_view(), name="platform-intelligence-chat"),
    path("platform/tokens/adjust/", PlatformTokenAdjustView.as_view(), name="platform-token-adjust"),
    path("", include(router.urls)),
]
