from .models import AuditLog


def client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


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
