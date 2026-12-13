from rest_framework import serializers

from .models import Plan, Subscription, TokenPackage, TokenTransaction


class PlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = Plan
        fields = (
            "id", "code", "name", "price_monthly", "price_yearly", "max_users", "ai_monthly_token_limit", "trial_tokens",
            "max_model_weight", "max_agents", "max_contacts", "max_rag_mb", "max_integrations", "max_sites",
            "rate_limit_per_minute", "features", "is_active",
        )


class SubscriptionSerializer(serializers.ModelSerializer):
    plan = PlanSerializer(read_only=True)
    is_valid = serializers.BooleanField(read_only=True)

    class Meta:
        model = Subscription
        fields = ("id", "plan", "status", "billing_cycle", "current_period_start", "current_period_end", "is_valid")


class TokenPackageSerializer(serializers.ModelSerializer):
    class Meta:
        model = TokenPackage
        fields = ("id", "code", "name", "tokens", "price", "validity_days")


class TokenTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = TokenTransaction
        fields = ("id", "kind", "amount", "balance_after", "lot_kind", "provider", "model", "weight", "real_tokens", "description", "created_at")
