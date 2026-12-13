from django.db.models import Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Company
from apps.core.permissions import IsAnyCompanyMember, IsPlatformAdmin, min_role

from . import mercadopago, tokens
from .models import ModelWeight, TokenPackage, TokenTransaction, TokenWallet, TxKind
from .serializers import TokenPackageSerializer, TokenTransactionSerializer


class TokenWalletView(APIView):
    """Saldo, ciclo e alertas de tokens da empresa."""
    permission_classes = [IsAnyCompanyMember]

    def get(self, request):
        return Response(tokens.summary(request.user.company))


class TokenTransactionsView(APIView):
    """Extrato imutável da carteira. `?kind=debit|grant|expire|refund|adjust&limit=50&offset=0`."""
    permission_classes = [IsAnyCompanyMember]

    def get(self, request):
        wallet = tokens.sync(request.user.company)
        qs = TokenTransaction.objects.filter(wallet=wallet)
        kind = request.query_params.get("kind")
        if kind in TxKind.values:
            qs = qs.filter(kind=kind)
        try:
            limit = max(1, min(200, int(request.query_params.get("limit", 50))))
            offset = max(0, int(request.query_params.get("offset", 0)))
        except ValueError:
            return Response({"detail": "limit e offset devem ser números inteiros."}, status=400)
        total = qs.count()
        return Response({"count": total, "results": TokenTransactionSerializer(qs[offset:offset + limit], many=True).data})


class TokenCatalogView(APIView):
    """Pacotes à venda e tabela pública de pesos por modelo (transparência de gasto)."""
    permission_classes = [IsAnyCompanyMember]

    def get(self, request):
        packages = TokenPackage.objects.filter(is_active=True)
        return Response({"packages": TokenPackageSerializer(packages, many=True).data, "weights": tokens.weights_table(),
                         "reference": "1 token WTX = 1 token de um modelo de referência de US$ 0,50 por milhão. Cada modelo tem um peso."})


class TokenPurchaseView(APIView):
    """Compra de pacote de tokens (somente administrador de empresa com assinatura ativa)."""
    permission_classes = [min_role("admin")]

    def post(self, request):
        company = request.user.company
        if not tokens.can_buy_packages(company):
            return Response({"detail": "Pacotes extras estão disponíveis para empresas com assinatura ativa."}, status=403)
        try:
            package = TokenPackage.objects.get(pk=request.data.get("package_id"), is_active=True)
        except (TokenPackage.DoesNotExist, ValueError, TypeError):
            return Response({"detail": "Pacote não encontrado."}, status=404)
        if not mercadopago.enabled():
            return Response({"detail": "Cobrança online não configurada."}, status=503)
        purchase = tokens.create_purchase(company, package, request.user)
        try:
            url = mercadopago.create_preference(purchase)
        except mercadopago.MercadoPagoError as exc:
            purchase.status = "canceled"
            purchase.save(update_fields=["status"])
            return Response({"detail": str(exc)}, status=502)
        return Response({"checkout_url": url, "purchase_id": purchase.pk}, status=status.HTTP_201_CREATED)


class PlatformTokenAdjustView(APIView):
    """Super admin: credita (positivo) ou retira (negativo) tokens de uma empresa. Fica registrado no extrato."""
    permission_classes = [IsPlatformAdmin]

    def post(self, request):
        try:
            company = Company.objects.get(pk=request.data.get("company_id"))
            amount = int(request.data.get("amount"))
        except (Company.DoesNotExist, ValueError, TypeError):
            return Response({"detail": "Informe company_id válido e amount inteiro."}, status=400)
        reason = str(request.data.get("reason", "")).strip()
        if not reason or amount == 0 or abs(amount) > 1_000_000_000:
            return Response({"detail": "Informe um motivo e uma quantidade entre -1 bilhão e 1 bilhão (diferente de zero)."}, status=400)
        tokens.adjust(company, amount, reason, actor=request.user)
        return Response(tokens.summary(company))
