"""Direitos do titular (LGPD): exportar os próprios dados, exportar os dados da empresa e excluir a conta."""
import json

from django.apps import apps
from django.core import serializers as dj_serializers
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import ProtectedError
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.billing import mercadopago
from apps.core.audit import AuditLog, log_action
from apps.core.models import TenantModel
from apps.core.permissions import min_role

from .models import Role
from .session_cookie import clear_refresh_cookie

# Dados da empresa que entram na exportação (portabilidade). Fora de propósito: credenciais de IA, vetores de busca,
# carteira/lotes de tokens e registros internos de cobrança.
COMPANY_EXPORT_MODELS = (
    "crm.Contact",
    "crm.Interaction",
    "crm.FollowUpTask",
    "scheduling.Service",
    "scheduling.Professional",
    "scheduling.WorkingHours",
    "scheduling.Appointment",
    "phase4.KnowledgeDocument",
    "sites.Site",
)


def _wipe_company(company):
    """Apaga todos os dados de negócio da empresa e a encerra, mantendo só o cadastro anonimizado e o extrato financeiro.

    O extrato de tokens é imutável e fica ligado à carteira (PROTECT) de propósito: é registro financeiro que a lei manda
    guardar. Por isso a empresa não é apagada do banco; ela fica inativa, sem nome e sem nenhum dado pessoal ou de clientes.
    """
    pending = [m for m in apps.get_models() if issubclass(m, TenantModel) and not m._meta.abstract]
    for _ in range(8):  # alguns modelos se protegem entre si (ex.: agendamento x serviço): repete até zerar
        left = []
        for model in pending:
            try:
                model.objects.filter(company=company).delete()
            except ProtectedError:
                left.append(model)
        if not left:
            break
        pending = left
    else:
        raise RuntimeError("Não foi possível apagar todos os dados da empresa.")
    sub = getattr(company, "subscription", None)
    if sub is not None:
        sub.external_customer_id = sub.external_subscription_id = ""
        sub.status = "canceled"
        sub.save(update_fields=["external_customer_id", "external_subscription_id", "status", "updated_at"])
    company.name = f"Empresa excluída {company.pk}"
    company.slug = f"excluida-{company.pk}"
    company.is_active = False
    company.save()


def _anonymize(user):
    user.ai_conversations.all().delete()
    user.email = f"excluido-{user.pk}@excluido.invalid"
    user.first_name = user.last_name = ""
    user.google_sub = None
    user.is_active = False
    user.set_unusable_password()
    user.save()


def _download(data, filename):
    response = HttpResponse(json.dumps(data, cls=DjangoJSONEncoder, ensure_ascii=False, indent=2), content_type="application/json; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store"
    return response


class MyDataExportView(APIView):
    """Tudo o que o sistema guarda sobre a própria pessoa: perfil, aceite dos termos, histórico de acessos e conversas com a IA."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "privacy"

    def get(self, request):
        user = request.user
        conversations = []
        for conv in user.ai_conversations.all().order_by("created_at"):
            conversations.append(
                {
                    "id": conv.pk,
                    "criada_em": conv.created_at,
                    "mensagens": [{"papel": m.role, "texto": m.content, "em": m.created_at} for m in conv.messages.all().order_by("created_at")],
                }
            )
        data = {
            "gerado_em": timezone.now(),
            "perfil": {
                "email": user.email,
                "nome": user.first_name,
                "sobrenome": user.last_name,
                "papel": user.role,
                "empresa": user.company.name if user.company_id else None,
                "email_confirmado": user.email_verified,
                "entra_com_google": bool(user.google_sub),
                "criado_em": user.created_at,
                "termos_aceitos": {"versao": user.terms_version or None, "em": user.terms_accepted_at},
            },
            "registro_de_acessos_e_acoes": list(
                AuditLog.objects.filter(user=user).order_by("created_at").values("created_at", "action", "ip_address")
            ),
            "conversas_com_a_ia": conversations,
        }
        log_action("privacy.export_me", request=request, user=user)
        return _download(data, "meus-dados.json")


class CompanyDataExportView(APIView):
    """Cópia dos dados da empresa (contatos, agenda, conhecimento, site) para portabilidade. Só administradores."""

    permission_classes = [min_role("admin")]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "privacy"

    def get(self, request):
        company = request.user.company
        data = {"gerado_em": timezone.now(), "empresa": {"nome": company.name, "criada_em": getattr(company, "created_at", None)}}
        for label in COMPANY_EXPORT_MODELS:
            model = apps.get_model(label)
            rows = dj_serializers.serialize("python", model.objects.filter(company=company), fields=[f.name for f in model._meta.fields if f.name not in ("company", "embedding")])
            data[label] = [{"id": r["pk"], **r["fields"]} for r in rows]
        log_action("privacy.export_company", request=request, user=request.user, company=company)
        return _download(data, "dados-da-empresa.json")


class DeleteAccountView(APIView):
    """Exclui a conta de quem está logado.

    - Confirmação: o e-mail digitado + a senha (quando a conta tem senha).
    - Quem é o único administrador de uma empresa com outras pessoas não pode sair antes de passar a administração.
    - Quem é a única pessoa da empresa só exclui a conta junto com a empresa (`delete_company: true`): apaga todos os dados
      e cancela a assinatura paga no Mercado Pago antes (se não der para cancelar, nada é apagado). A empresa fica
      encerrada e anonimizada; só o extrato financeiro é mantido (ver `_wipe_company`).
    - Nos demais casos a conta é anonimizada; registros de acesso ficam pelo prazo legal.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "privacy"

    def post(self, request):
        user = request.user
        if user.is_platform_admin:
            return Response({"detail": "A conta de superadministrador não pode ser excluída por aqui."}, status=403)
        confirm = str(request.data.get("confirm_email") or "").strip().lower()
        if confirm != user.email:
            return Response({"detail": "Digite o seu e-mail exatamente como cadastrado para confirmar."}, status=400)
        if user.has_usable_password():
            password = request.data.get("password")
            if not isinstance(password, str) or not user.check_password(password):
                log_action("privacy.delete_refused_password", request=request, user=user)
                return Response({"detail": "Senha incorreta."}, status=400)

        company = user.company
        others = company.users.filter(is_active=True).exclude(pk=user.pk)
        other_admins = others.filter(role=Role.ADMIN).exists()
        if user.role == Role.ADMIN and not other_admins and others.exists():
            return Response(
                {"detail": "Você é o único administrador. Torne outra pessoa administradora ou remova os outros usuários antes de excluir a conta."},
                status=409,
            )
        delete_company = not others.exists()
        if delete_company and request.data.get("delete_company") is not True:
            return Response(
                {"detail": "Você é a única pessoa desta empresa: excluir a conta apaga também a empresa e todos os dados dela. Confirme para continuar.", "code": "delete_company_required"},
                status=409,
            )

        if delete_company:
            sub = getattr(company, "subscription", None)
            if sub is not None and sub.external_subscription_id and sub.status != "canceled":
                try:
                    mercadopago.cancel_preapproval(sub.external_subscription_id)
                except mercadopago.MercadoPagoNotConfigured:
                    return Response({"detail": "Não foi possível cancelar a assinatura agora. Fale com o suporte antes de excluir."}, status=503)
                except mercadopago.MercadoPagoError:
                    return Response({"detail": "Não foi possível cancelar a assinatura no Mercado Pago. Tente de novo em instantes."}, status=502)
            log_action("privacy.company_deleted", request=request, user=user, company=company, company_name=company.name)
            with transaction.atomic():
                _wipe_company(company)
                _anonymize(user)
        else:
            log_action("privacy.account_deleted", request=request, user=user, company=company)
            with transaction.atomic():
                _anonymize(user)
        response = Response(status=204)
        clear_refresh_cookie(response)
        return response
