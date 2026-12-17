"""Login com Google: valida o ID token (JWT assinado pelo Google) que o botão oficial entrega ao navegador.

Não precisa de segredo, só do Client ID público (GOOGLE_CLIENT_ID). Conferimos a assinatura com as chaves públicas do Google
(cache de 1 h), o destinatário (`aud` = nosso Client ID, o que impede aceitar um token emitido para outro site), o emissor
(`iss`) e a validade (`exp`).
"""
import jwt
from django.conf import settings

CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")

_jwk_client = jwt.PyJWKClient(CERTS_URL, cache_keys=True, lifespan=3600, timeout=5)


class InvalidGoogleToken(Exception):
    """O token não é válido para este site (assinatura, destinatário, emissor ou validade)."""


class GoogleUnavailable(Exception):
    """Não foi possível buscar as chaves do Google agora."""


def verify_credential(credential: str) -> dict:
    client_id = settings.GOOGLE_CLIENT_ID
    if not client_id:
        raise InvalidGoogleToken("Login com Google não configurado.")
    try:
        key = _jwk_client.get_signing_key_from_jwt(credential)
        claims = jwt.decode(
            credential,
            key.key,
            algorithms=["RS256"],
            audience=client_id,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            leeway=10,
        )
    except jwt.PyJWKClientConnectionError as exc:
        raise GoogleUnavailable(str(exc)) from exc
    except jwt.PyJWTError as exc:
        raise InvalidGoogleToken(str(exc)) from exc
    if claims.get("iss") not in ISSUERS:
        raise InvalidGoogleToken("Emissor inesperado.")
    return claims
