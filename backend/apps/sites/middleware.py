from django.conf import settings

from . import public


class SiteHostMiddleware:
    """Responde pelos sites dos clientes quando o host é `<endereço>.<SITES_BASE_DOMAIN>`.

    Fica antes do CSRF: o formulário público não tem sessão, e é protegido por limite de envios, armadilha para robôs
    e checagem de origem.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        base = (getattr(settings, "SITES_BASE_DOMAIN", "") or "").lower()
        if base:
            host = request.get_host().split(":")[0].lower()
            suffix = "." + base
            if host.endswith(suffix):
                subdomain = host[: -len(suffix)]
                if subdomain and "." not in subdomain:
                    return public.serve(request, subdomain, path=request.path, home_url="/", form_action="/contato")
        return self.get_response(request)
