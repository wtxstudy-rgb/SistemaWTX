"""Configurações de produção: falham fechado, mas listam TODOS os problemas de uma vez (sem mostrar valores).

Selecionado automaticamente quando `DJANGO_DEBUG` não está ligado (ver `config/entrypoint.py`).
"""
import os
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

from .settings import *  # noqa: F403

_problems: list[str] = []


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        _problems.append(f"{name} é obrigatório em produção.")
    return value


SECRET_KEY = required("DJANGO_SECRET_KEY")
if SECRET_KEY and (len(SECRET_KEY) < 50 or SECRET_KEY.startswith(("django-insecure-", "dev-only"))):
    _problems.append("DJANGO_SECRET_KEY deve ter ao menos 50 caracteres aleatórios.")
DEBUG = False

ALLOWED_HOSTS = [h.strip() for h in required("DJANGO_ALLOWED_HOSTS").split(",") if h.strip()]
if "*" in ALLOWED_HOSTS:
    _problems.append("DJANGO_ALLOWED_HOSTS deve listar hosts explícitos, sem '*'.")
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):  # nome público do próprio serviço no Render (definido pela plataforma)
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"].strip())
if SITES_BASE_DOMAIN:  # noqa: F405
    # Aceita apenas subdomínios do domínio dos sites (".dominio" vale para *.dominio), nunca qualquer host.
    ALLOWED_HOSTS.append("." + SITES_BASE_DOMAIN)  # noqa: F405
SITES_PATH_ROUTES = False

DATABASE_URL = required("DATABASE_URL")
if DATABASE_URL:
    if urlparse(DATABASE_URL).scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
        _problems.append("DATABASE_URL deve apontar para PostgreSQL; SQLite não é permitido.")
    else:
        DATABASES = {
            "default": dj_database_url.parse(
                DATABASE_URL,
                conn_max_age=600,  # reaproveita a conexão: abrir uma nova (TCP + TLS + login) custa mais que a própria consulta
                conn_health_checks=True,  # descarta conexões que o Neon fechou por inatividade, sem erro para o usuário
                ssl_require=os.environ.get("DB_SSL_REQUIRE", "1") == "1",
            )
        }  # noqa: F405

CREDENTIALS_ENCRYPTION_KEY = required("CREDENTIALS_ENCRYPTION_KEY")
if CREDENTIALS_ENCRYPTION_KEY:
    try:
        Fernet(CREDENTIALS_ENCRYPTION_KEY.encode("ascii"))  # a construção valida codificação e tamanho
    except (ValueError, UnicodeEncodeError, InvalidToken):
        _problems.append("CREDENTIALS_ENCRYPTION_KEY deve ser uma chave Fernet válida.")

AI_ALLOW_MOCK = False
# A IA nunca roda dentro da requisição em produção: usa a fila (PostgreSQL por padrão, ou Celery com REDIS_URL).
AI_RUN_INLINE = False
CELERY_TASK_ALWAYS_EAGER = False

SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", "31536000"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", False)  # noqa: F405
SECURE_HSTS_PRELOAD = env_bool("SECURE_HSTS_PRELOAD", False)  # noqa: F405
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
CORS_ALLOWED_ORIGINS = [o.strip() for o in required("CORS_ALLOWED_ORIGINS").split(",") if o.strip()]
if any(o.startswith("http://") and "localhost" not in o and "127.0.0.1" not in o for o in CORS_ALLOWED_ORIGINS):
    _problems.append("CORS_ALLOWED_ORIGINS deve usar HTTPS (http só é aceito para localhost).")

# E-mail (recuperação de senha). Não derruba o servidor se faltar: o pedido de recuperação registra o erro e responde
# normalmente. `POST /api/auth/email-test/` (admin da plataforma) diagnostica. Use a Brevo por API (Render grátis bloqueia SMTP).
if PASSWORD_RESET_FRONTEND_URL and not PASSWORD_RESET_FRONTEND_URL.startswith("https://"):  # noqa: F405
    _problems.append("PASSWORD_RESET_FRONTEND_URL deve usar HTTPS.")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "1") == "1"
EMAIL_USE_SSL = os.environ.get("EMAIL_USE_SSL", "0") == "1"
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    _problems.append("EMAIL_USE_TLS e EMAIL_USE_SSL não podem estar ativos juntos.")
MIDDLEWARE.insert(2, "whitenoise.middleware.WhiteNoiseMiddleware")  # noqa: F405
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
STATIC_URL = "/static/"

if _problems:
    raise RuntimeError(
        "Configuração de produção incompleta. Corrija as variáveis de ambiente abaixo (valores nunca são exibidos):\n- "
        + "\n- ".join(_problems)
    )

# Monitoramento de erros opcional (SENTRY_DSN); ver config/monitoring.py. Sem DSN, não faz nada.
from .monitoring import init_sentry  # noqa: E402

init_sentry()
