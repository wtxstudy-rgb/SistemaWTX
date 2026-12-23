"""Bloqueio temporário de login após muitas senhas erradas no mesmo e-mail.

- Conta o número de falhas por e-mail numa janela de 15 minutos (o e-mail só entra como hash).
- Ao chegar em LOCK_THRESHOLD falhas, o login desse e-mail fica bloqueado por LOCK_SECONDS, mesmo com a senha certa,
  e o dono da conta recebe um aviso por e-mail.
- Vale igual para e-mails que não existem: assim a resposta não revela quais contas estão cadastradas.
- Fica no cache (sem migração); o bloqueio some sozinho. Quem esqueceu a senha ainda pode usar "Esqueci a senha".
"""
import hashlib
import logging
import math
import time

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail

from .models import User

logger = logging.getLogger("wtx.security")

LOCK_THRESHOLD = 10
MFA_LOCK_THRESHOLD = 5  # códigos errados na verificação em duas etapas (contador separado, não zera ao acertar a senha)
FAILURE_WINDOW_SECONDS = 900
LOCK_SECONDS = 900

MESSAGE = "Muitas tentativas de login. Por segurança, aguarde {minutes} minuto(s) ou use “Esqueci a senha”."


def _digest(email: str) -> str:
    return hashlib.sha256(email.strip().lower()[:254].encode()).hexdigest()[:32]


def _fail_key(email: str, scope: str = "login") -> str:
    return f"{scope}_fail:" + _digest(email)  # no escopo "login", a mesma chave do alerta de login suspeito


def _lock_key(email: str, scope: str = "login") -> str:
    return f"{scope}_lock:" + _digest(email)


def seconds_locked(email: str, scope: str = "login") -> int:
    """Segundos que faltam para o login deste e-mail voltar a funcionar (0 = liberado)."""
    until = cache.get(_lock_key(email, scope))
    if not until:
        return 0
    return max(0, math.ceil(until - time.time()))


def message(seconds: int) -> str:
    return MESSAGE.format(minutes=max(1, math.ceil(seconds / 60)))


def register_failure(email: str, scope: str = "login") -> int:
    """Soma uma falha. Ao atingir o limite, bloqueia e avisa o dono. Devolve o total de falhas na janela."""
    key = _fail_key(email, scope)
    cache.add(key, 0, FAILURE_WINDOW_SECONDS)
    try:
        count = cache.incr(key)
    except ValueError:
        return 0
    if count == (MFA_LOCK_THRESHOLD if scope == "mfa" else LOCK_THRESHOLD):
        cache.set(_lock_key(email, scope), time.time() + LOCK_SECONDS, LOCK_SECONDS)
        _notify_owner(email)
    return count


def clear(email: str, scope: str = "login") -> None:
    cache.delete(_fail_key(email, scope))


def _notify_owner(email: str) -> None:
    user = User.objects.filter(email=email.strip().lower(), is_active=True).first()
    if not user:
        return
    try:
        send_mail(
            "Tentativas de acesso à sua conta — WTX Intelligence",
            "Houve várias tentativas de login com senha errada na sua conta e, por segurança, o acesso foi bloqueado "
            f"por {LOCK_SECONDS // 60} minutos.\n\nSe foi você, aguarde esse tempo ou use “Esqueci a senha” na tela de login. "
            "Se não foi, recomendamos trocar a senha agora.",
            settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False,
        )
    except Exception:
        logger.exception("Falha ao enviar o aviso de bloqueio de conta.")
