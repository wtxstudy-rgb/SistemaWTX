import json
import os

from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsAnyCompanyMember, IsPlatformAdmin, min_role

from . import mercadopago, services
from .models import BillingAuditLog, Plan, Subscription
from .serializers import PlanSerializer, SubscriptionSerializer


class PlanViewSet(viewsets.ModelViewSet):
    """Planos: leitura para usuários de empresas; edição somente pelo superadministrador WTX."""
    serializer_class = PlanSerializer
    queryset = Plan.objects.all()
    pagination_class = None

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAnyCompanyMember()] if not self._is_platform_admin() else [IsPlatformAdmin()]
        return [IsPlatformAdmin()]

    def _is_platform_admin(self):
        user = self.request.user
        return bool(user and user.is_authenticated and user.is_platform_admin)

    def get_queryset(self):
        qs = Plan.objects.all()
        return qs if self._is_platform_admin() else qs.filter(is_active=True)


class MySubscriptionView(APIView):
    permission_classes = [IsAnyCompanyMember]

    def get(self, request):
        subscription = getattr(request.user.company, "subscription", None)
        if subscription is None:
            return Response({"detail": "Empresa sem assinatura."}, status=404)
        return Response(SubscriptionSerializer(subscription).data)


class BillingSummaryView(APIView):
    """Plano, limites e uso do mês vigente do tenant autenticado."""
    permission_classes = [IsAnyCompanyMember]

    def get(self, request):
        company = request.user.company
        sub = getattr(company, "subscription", None)
        if sub is None:
            return Response({"detail": "Empresa sem assinatura."}, status=404)
        start = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        try:
            from apps.ai.models import AgentRun
            usage = AgentRun.objects.for_company(company).filter(created_at__gte=start).aggregate(
                input_tokens=Sum("input_tokens"), output_tokens=Sum("output_tokens"), calls=Count("id"))
            in_tokens, out_tokens = usage["input_tokens"] or 0, usage["output_tokens"] or 0
        except (ImportError, AttributeError):
            in_tokens = out_tokens = 0
            usage = {"calls": 0}
        active_users = company.users.filter(is_active=True).count()
        return Response({
            "subscription": SubscriptionSerializer(sub).data,
            "period": {"start": sub.current_period_start, "end": sub.current_period_end},
            "plan": PlanSerializer(sub.plan).data,
            "usage": {"users": active_users, "user_limit": sub.plan.max_users, "ai_tokens": in_tokens + out_tokens,
                      "ai_input_tokens": in_tokens, "ai_output_tokens": out_tokens,
                      "ai_token_limit": sub.plan.ai_monthly_token_limit, "ai_calls": usage.get("calls") or 0,
                      "period_start": start},
            "payment_provider": {"enabled": services.payment_provider_enabled() or mercadopago.webhook_enabled(), "checkout_enabled": mercadopago.enabled(), "provider": "mercadopago" if mercadopago.enabled() else "none"},
        })


class PlatformBillingView(APIView):
    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        rows = Subscription.objects.select_related("company", "plan").order_by("company__name")
        return Response([{"id": s.id, "company_id": s.company_id, "company": s.company.name,
                          "plan": PlanSerializer(s.plan).data, "status": s.status,
                          "current_period_start": s.current_period_start, "current_period_end": s.current_period_end,
                          "is_valid": s.is_valid} for s in rows])

    def patch(self, request):
        if set(request.data) - {"subscription_id", "status", "plan_id", "current_period_start", "current_period_end"}:
            return Response({"detail": "Campos não permitidos."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            sub = Subscription.objects.select_related("plan", "company").get(pk=request.data.get("subscription_id"))
        except (Subscription.DoesNotExist, ValueError, TypeError):
            return Response({"detail": "Assinatura não encontrada."}, status=404)
        before_plan = sub.plan_id
        if "plan_id" in request.data:
            try:
                sub.plan = Plan.objects.get(pk=request.data["plan_id"], is_active=True)
            except (Plan.DoesNotExist, ValueError, TypeError):
                return Response({"detail": "Plano ativo não encontrado."}, status=400)
            sub.save(update_fields=["plan", "updated_at"])
            BillingAuditLog.objects.create(subscription=sub, company=sub.company, actor=request.user,
                action="admin:plan_changed", metadata={"from_plan_id": before_plan, "to_plan_id": sub.plan_id})
        if "status" in request.data:
            services.transition_subscription(sub, request.data["status"], actor=request.user, source="admin:status_changed")
        for field in ("current_period_start", "current_period_end"):
            if field in request.data:
                parsed = parse_datetime(request.data[field]) if isinstance(request.data[field], str) else None
                if parsed is None:
                    return Response({field: "Informe uma data ISO-8601 válida."}, status=400)
                setattr(sub, field, parsed)
        if "current_period_start" in request.data or "current_period_end" in request.data:
            sub.save(update_fields=["current_period_start", "current_period_end", "updated_at"])
        return Response(SubscriptionSerializer(sub).data)


class BillingWebhookView(APIView):
    """Webhook público, porém exige segredo configurado e HMAC verificado."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        secret = os.environ.get("BILLING_WEBHOOK_SECRET", "").strip()
        if not secret:
            return Response({"detail": "Webhook desativado: segredo não configurado."}, status=503)
        signature = request.headers.get("X-Billing-Signature", "")
        if not services.verify_webhook_signature(request.body, signature, secret=secret):
            return Response({"detail": "Assinatura inválida."}, status=400)
        try:
            event = json.loads(request.body)
        except (ValueError, UnicodeDecodeError):
            return Response({"detail": "JSON inválido."}, status=400)
        if not isinstance(event, dict):
            return Response({"detail": "Envelope inválido."}, status=400)
        result = services.process_provider_event(event, provider=os.environ.get("BILLING_PROVIDER", "generic"))
        return Response(result)


class CheckoutView(APIView):
    """Inicia a assinatura de um plano no Mercado Pago. Só o administrador da empresa."""
    permission_classes = [min_role("admin")]

    def post(self, request):
        if not mercadopago.enabled():
            return Response({"detail": "Cobrança online não configurada."}, status=503)
        try:
            plan = Plan.objects.get(code=str(request.data.get("plan_code", "")), is_active=True)
        except Plan.DoesNotExist:
            return Response({"detail": "Plano não encontrado."}, status=404)
        sub = getattr(request.user.company, "subscription", None)
        if sub is None:
            sub = services.start_trial(request.user.company)
        cycle = str(request.data.get("cycle") or "monthly")
        if sub.status == "active" and sub.plan_id == plan.pk and sub.is_valid and sub.billing_cycle == cycle:
            return Response({"detail": "Este já é o plano atual."}, status=400)
        email = str(request.data.get("payer_email") or request.user.email)
        try:
            url = mercadopago.start_checkout(sub, plan, email, cycle)
        except mercadopago.MercadoPagoError as exc:
            return Response({"detail": str(exc)}, status=400 if ("preço" in str(exc) or "inválido" in str(exc)) else 502)
        return Response({"checkout_url": url})


class CancelSubscriptionView(APIView):
    permission_classes = [min_role("admin")]

    def post(self, request):
        sub = getattr(request.user.company, "subscription", None)
        if sub is None or not sub.external_subscription_id:
            return Response({"detail": "Não há assinatura paga para cancelar."}, status=400)
        try:
            mercadopago.cancel_preapproval(sub.external_subscription_id)
            mercadopago.sync_from_preapproval(sub.external_subscription_id)
        except mercadopago.MercadoPagoNotConfigured:
            return Response({"detail": "Cobrança online não configurada."}, status=503)
        except mercadopago.MercadoPagoError as exc:
            return Response({"detail": str(exc)}, status=502)
        sub.refresh_from_db()
        return Response(SubscriptionSerializer(sub).data)


class MercadoPagoWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    def post(self, request):
        if not mercadopago.webhook_enabled():
            return Response({"detail": "Webhook desativado: segredo não configurado."}, status=503)
        body = request.data if isinstance(request.data, dict) else {}
        nested = body.get("data") if isinstance(body.get("data"), dict) else {}
        data_id = request.query_params.get("data.id") or nested.get("id")
        request_id = request.headers.get("x-request-id", "")
        if not mercadopago.verify_signature(signature=request.headers.get("x-signature", ""), request_id=request_id, data_id=data_id):
            return Response({"detail": "Assinatura inválida."}, status=400)
        topic = request.query_params.get("type") or request.query_params.get("topic") or body.get("type") or ""
        if not data_id:
            return Response({"received": True, "ignored": True})
        key = request_id or f"{topic}:{data_id}:{request.headers.get('x-signature', '')[:60]}"
        try:
            return Response(mercadopago.process_notification(topic=topic, data_id=str(data_id), event_key=key))
        except mercadopago.MercadoPagoError:
            return Response({"detail": "Falha temporária ao consultar o Mercado Pago."}, status=502)  # o MP reenvia
