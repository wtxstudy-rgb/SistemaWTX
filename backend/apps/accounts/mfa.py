"""Verificação em duas etapas (TOTP, RFC 6238) com aplicativo autenticador e códigos de recuperação.

- Segredo de 160 bits guardado criptografado (mesma chave das credenciais). Códigos de 6 dígitos a cada 30 s,
  aceitando 1 passo para cada lado (relógio levemente fora).
- Um código já usado não vale de novo (`totp_last_step`).
- Códigos de recuperação: 8, de uso único, guardados só como hash; aparecem uma única vez, na ativação.
- Passo extra do login: senha certa gera um `mfa_token` assinado, de 5 minutos, que só serve para o endpoint do código.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from django.core import signing

from apps.core.crypto import decrypt_secret, encrypt_secret

STEP = 30
DIGITS = 6
WINDOW = 1
RECOVERY_CODES = 8
MFA_TOKEN_SALT = "wtx.accounts.mfa-login"
MFA_TOKEN_MAX_AGE = 300
ISSUER = "WTX Intelligence"


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _hotp(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** DIGITS)
    return str(value).zfill(DIGITS)


def code_at(secret: str, at: float | None = None) -> str:
    return _hotp(secret, int((at if at is not None else time.time()) // STEP))


def provisioning_uri(secret: str, email: str) -> str:
    label = quote(f"{ISSUER}:{email}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(ISSUER)}&algorithm=SHA1&digits={DIGITS}&period={STEP}"


def user_secret(user) -> str:
    return decrypt_secret(user.totp_secret_enc) if user.totp_secret_enc else ""


def set_user_secret(user, secret: str) -> None:
    user.totp_secret_enc = encrypt_secret(secret)


def _normalize(code) -> str:
    return "".join(ch for ch in str(code or "") if ch.isalnum()).lower()[:32]


def verify_totp(user, code, now: float | None = None) -> bool:
    """Confere o código e consome o passo (um código não vale duas vezes). Salva `totp_last_step` quando aceita."""
    digits = _normalize(code)
    if len(digits) != DIGITS or not digits.isdigit():
        return False
    secret = user_secret(user)
    if not secret:
        return False
    current = int((now if now is not None else time.time()) // STEP)
    for step in range(current - WINDOW, current + WINDOW + 1):
        if step > user.totp_last_step and hmac.compare_digest(_hotp(secret, step), digits):
            user.totp_last_step = step
            user.save(update_fields=["totp_last_step"])
            return True
    return False


def _hash_recovery(code: str) -> str:
    return hashlib.sha256(_normalize(code).encode()).hexdigest()


def generate_recovery_codes(user) -> list[str]:
    """Cria um conjunto novo (o anterior deixa de valer). Devolve os códigos em texto, para mostrar uma única vez."""
    codes = [f"{secrets.token_hex(2)}-{secrets.token_hex(2)}-{secrets.token_hex(2)}" for _ in range(RECOVERY_CODES)]
    user.recovery_codes = [_hash_recovery(c) for c in codes]
    return codes


def use_recovery_code(user, code) -> bool:
    digest = _hash_recovery(code)
    for stored in list(user.recovery_codes):
        if hmac.compare_digest(stored, digest):
            user.recovery_codes = [c for c in user.recovery_codes if c != stored]
            user.save(update_fields=["recovery_codes"])
            return True
    return False


def verify_any(user, code) -> bool:
    return verify_totp(user, code) or use_recovery_code(user, code)


def make_login_token(user) -> str:
    return signing.dumps({"u": user.pk, "p": user.password[-12:]}, salt=MFA_TOKEN_SALT)


def read_login_token(token: str):
    """Devolve o id do usuário, ou None se o token for inválido, vencido ou se a senha mudou desde a emissão."""
    try:
        data = signing.loads(str(token or ""), salt=MFA_TOKEN_SALT, max_age=MFA_TOKEN_MAX_AGE)
        return data["u"], data["p"]
    except (signing.BadSignature, KeyError, TypeError):
        return None
