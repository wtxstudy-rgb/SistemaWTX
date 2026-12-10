import ipaddress

from rest_framework.throttling import BaseThrottle

from .models import AuditLog


def client_ip(request):
    """IP do cliente pela mesma regra do limite de requisições do DRF (respeita NUM_PROXIES).

    Nunca confia no primeiro item de X-Forwarded-For: quem controla esse item é o cliente.
    """
    if request is None:
        return None
    ident = BaseThrottle().get_ident(request)
    try:
        return str(ipaddress.ip_address((ident or "").strip()))
    except ValueError:
        remote = request.META.get("REMOTE_ADDR")
        try:
            return str(ipaddress.ip_address(remote)) if remote else None
        except ValueError:
            return None


def log_action(action, *, request=None, user=None, company=None, target=None, **metadata):
    """Grava um registro de auditoria. Nunca inclua senhas, tokens ou API keys em `metadata`."""
    user = user or (getattr(request, "user", None) if request is not None else None)
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None
    if company is None and user is not None:
        company = getattr(user, "company", None)
    return AuditLog.objects.create(
        company=company,
        user=user,
        action=action,
        target_type=target.__class__.__name__ if target is not None else "",
        target_id=str(getattr(target, "pk", "")) if target is not None else "",
        metadata=metadata,
        ip_address=client_ip(request),
    )
