"""Cookie HttpOnly do refresh token (opcional) e revogação de sessões.

Compatível com clientes antigos: nada muda para quem não envia o cabeçalho `X-WTX-Session: cookie`.

- O cookie é `HttpOnly` (JavaScript não lê), `Secure` e restrito ao caminho /api/auth/.
- `SameSite`: o Render serve front e API em subdomínios de `onrender.com`, que contam como sites diferentes, então ali
  precisa ser `None`. Em domínio próprio com os dois subdomínios (app.… e api.…) use `Lax` (REFRESH_COOKIE_SAMESITE=Lax).
- CSRF: ler o cookie exige o cabeçalho customizado (o navegador faz preflight CORS e só origens permitidas passam)
  e, quando há `Origin`, ela precisa estar na lista CORS.
- `REFRESH_COOKIE_ONLY=1` tira o refresh do corpo da resposta (o JavaScript nunca o vê). Só ligue quando front e API
  estiverem no mesmo site, porque navegadores que bloqueiam cookies de terceiros (Safari) perderiam a sessão.
"""
from django.conf import settings
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

COOKIE_NAME = "wtx_rt"
COOKIE_PATH = "/api/auth/"
HEADER = "HTTP_X_WTX_SESSION"


def wants_cookie(request) -> bool:
    return request.META.get(HEADER, "").strip().lower() == "cookie"


def origin_allowed(request) -> bool:
    origin = request.headers.get("Origin", "")
    return not origin or origin in settings.CORS_ALLOWED_ORIGINS


def cookie_value(request) -> str:
    """Refresh vindo do cookie, só se o pedido passar nas defesas contra CSRF."""
    if wants_cookie(request) and origin_allowed(request):
        return request.COOKIES.get(COOKIE_NAME, "")
    return ""


def set_refresh_cookie(response, refresh: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        refresh,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        path=COOKIE_PATH,
        secure=settings.REFRESH_COOKIE_SECURE,
        httponly=True,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


def clear_refresh_cookie(response) -> None:
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, samesite=settings.REFRESH_COOKIE_SAMESITE)


def apply_to_response(request, response) -> None:
    """Se o cliente pediu sessão por cookie, grava o refresh do corpo no cookie (e o remove do corpo, se configurado)."""
    if not wants_cookie(request) or not origin_allowed(request) or not isinstance(response.data, dict):
        return
    refresh = response.data.get("refresh")
    if not refresh:
        return
    set_refresh_cookie(response, refresh)
    if settings.REFRESH_COOKIE_ONLY:
        response.data.pop("refresh", None)  # a resposta DRF só é renderizada depois da view: o corpo sai sem o refresh


def revoke_user_sessions(user) -> int:
    """Invalida todos os refresh tokens do usuário (troca de senha, perda de acesso, desativação)."""
    count = 0
    for outstanding in OutstandingToken.objects.filter(user=user):
        _, created = BlacklistedToken.objects.get_or_create(token=outstanding)
        count += int(created)
    return count
