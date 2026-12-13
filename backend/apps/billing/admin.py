from django.contrib import admin

from .models import BillingAuditLog, Coupon, CouponRedemption, BillingEvent, ModelWeight, Plan, Subscription, TokenPackage, TokenPurchase, TokenTransaction, TokenWallet


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "price_monthly", "price_yearly", "max_users", "ai_monthly_token_limit", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("company", "plan", "status", "current_period_start", "current_period_end")
    list_filter = ("status", "plan")
    search_fields = ("company__name", "external_customer_id", "external_subscription_id")
    readonly_fields = ("created_at", "updated_at")


@admin.register(BillingEvent)
class BillingEventAdmin(admin.ModelAdmin):
    list_display = ("provider", "event_id", "event_type", "subscription", "processed_at", "created_at")
    list_filter = ("provider", "event_type")
    search_fields = ("event_id",)
    readonly_fields = ("provider", "event_id", "event_type", "subscription", "payload", "processed_at", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BillingAuditLog)
class BillingAuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "company", "action", "from_status", "to_status", "actor")
    list_filter = ("action", "from_status", "to_status")
    readonly_fields = tuple(field.name for field in BillingAuditLog._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ModelWeight)
class ModelWeightAdmin(admin.ModelAdmin):
    list_display = ("provider", "model", "weight", "note", "updated_at")
    search_fields = ("model",)


@admin.register(TokenPackage)
class TokenPackageAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "tokens", "price", "validity_days", "is_active")


@admin.register(TokenWallet)
class TokenWalletAdmin(admin.ModelAdmin):
    list_display = ("company", "cycle_start", "cycle_end", "cycle_allotment")
    readonly_fields = [f.name for f in TokenWallet._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(TokenTransaction)
class TokenTransactionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "wallet", "kind", "amount", "balance_after", "model")
    list_filter = ("kind",)
    readonly_fields = [f.name for f in TokenTransaction._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TokenPurchase)
class TokenPurchaseAdmin(admin.ModelAdmin):
    list_display = ("company", "package", "price", "status", "created_at", "paid_at")
    list_filter = ("status",)


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ("code", "tokens", "redemptions", "max_redemptions", "valid_until", "is_active")


@admin.register(CouponRedemption)
class CouponRedemptionAdmin(admin.ModelAdmin):
    list_display = ("coupon", "company", "created_at")
    readonly_fields = [f.name for f in CouponRedemption._meta.fields]

    def has_add_permission(self, request):
        return False
