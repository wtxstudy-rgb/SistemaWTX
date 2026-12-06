"""Fail-closed production settings layered over the existing project defaults."""
import os
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

from .settings import *  # noqa: F403


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} é obrigatório em produção.")
    return value


SECRET_KEY = required("DJANGO_SECRET_KEY")
if len(SECRET_KEY) < 50 or SECRET_KEY.startswith(("django-insecure-", "dev-only")):
    raise RuntimeError("DJANGO_SECRET_KEY deve ter ao menos 50 caracteres aleatórios.")
DEBUG = False

ALLOWED_HOSTS = [h.strip() for h in required("DJANGO_ALLOWED_HOSTS").split(",") if h.strip()]
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise RuntimeError("DJANGO_ALLOWED_HOSTS deve listar hosts explícitos, sem '*'.")

DATABASE_URL = required("DATABASE_URL")
if urlparse(DATABASE_URL).scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
    raise RuntimeError("DATABASE_URL deve apontar para PostgreSQL; SQLite não é permitido.")
DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=60, ssl_require=os.environ.get("DB_SSL_REQUIRE", "1") == "1")}

CREDENTIALS_ENCRYPTION_KEY = required("CREDENTIALS_ENCRYPTION_KEY")
try:
    _fernet = Fernet(CREDENTIALS_ENCRYPTION_KEY.encode("ascii"))
    # Ensure a valid key decodes to 32 bytes; construction validates encoding/length.
    del _fernet
except (ValueError, UnicodeEncodeError, InvalidToken) as exc:
    raise RuntimeError("CREDENTIALS_ENCRYPTION_KEY deve ser uma chave Fernet válida.") from exc

AI_ALLOW_MOCK = False
AI_RUN_INLINE = False
CELERY_TASK_ALWAYS_EAGER = False

SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", "31536000"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = env_bool("SECURE_HSTS_PRELOAD", False)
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
MIDDLEWARE.insert(2, "whitenoise.middleware.WhiteNoiseMiddleware")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
STATIC_URL = "/static/"

# Django's system check enforces a sufficiently strong production secret.

# Cache compartilhado (Redis): rate limits do DRF e a fila de provedores do assistente valem para todos os workers.
if os.environ.get("REDIS_URL"):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": os.environ["REDIS_URL"]}}
