import json
import os
from datetime import timedelta
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default=False):
    return os.environ.get(name, "1" if default else "0").lower() in ("1", "true", "yes")


DEBUG = env_bool("DJANGO_DEBUG", False)
if DEBUG and os.environ.get("RENDER"):  # a plataforma Render define RENDER=true
    raise RuntimeError("DJANGO_DEBUG não pode estar ligado no Render: remova a variável.")

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-change-me-rotate-before-production"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY é obrigatório fora do modo DEBUG.")

ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]

# --- Sites dos clientes ---
# Domínio base dos sites publicados: o site da empresa fica em <endereço>.<SITES_BASE_DOMAIN>. Vazio = publicação desligada.
SITES_BASE_DOMAIN = os.environ.get("SITES_BASE_DOMAIN", "").strip().lower().lstrip(".")
SITES_PUBLIC_URL_TEMPLATE = os.environ.get("SITES_PUBLIC_URL_TEMPLATE", "https://{sub}.{base}")
# Rotas /s/<endereço>/ para testar localmente sem DNS. Só ligam por padrão com DJANGO_DEBUG=1.
SITES_PATH_ROUTES = env_bool("SITES_PATH_ROUTES", DEBUG)
if SITES_BASE_DOMAIN:
    ALLOWED_HOSTS.append("." + SITES_BASE_DOMAIN)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "apps.core",
    "apps.accounts",
    "apps.billing",
    "apps.crm",
    "apps.scheduling",
    "apps.dashboard",
    "apps.ai",
    "apps.phase4",
    "apps.assistant",
    "apps.sites",
    "apps.messaging",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "apps.sites.middleware.SiteHostMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Banco: PostgreSQL via DATABASE_URL; sem ela, SQLite local (útil para testes).
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
        conn_health_checks=True,  # descarta conexões que o servidor (ex.: Neon) fechou por inatividade, sem erro para o usuário
    )
}

AUTH_USER_MODEL = "accounts.User"

PASSWORD_HASHERS = [
    "apps.accounts.hashers.WTXArgon2PasswordHasher",
    "django.contrib.auth.hashers.Argon2PasswordHasher",  # valida hashes antigos (parâmetros padrão do Django)
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = [o for o in os.environ.get("CORS_ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o]
# Cookie HttpOnly do refresh token (ver apps/accounts/session_cookie.py). Só origens da lista acima recebem credenciais.
CORS_ALLOW_CREDENTIALS = True
from corsheaders.defaults import default_headers  # noqa: E402

CORS_ALLOW_HEADERS = (*default_headers, "x-wtx-session")
REFRESH_COOKIE_SECURE = not DEBUG
REFRESH_COOKIE_SAMESITE = os.environ.get("REFRESH_COOKIE_SAMESITE", "Lax" if DEBUG else "None")
REFRESH_COOKIE_ONLY = env_bool("REFRESH_COOKIE_ONLY", False)

# Quantos proxies confiáveis ficam entre o cliente e o Django (nginx do compose = 1; com proxy TLS na frente = 2).
# O DRF usa isso para achar o IP real em X-Forwarded-For. Sem isso, o cliente forja o cabeçalho e burla o limite de requisições.
# Cache compartilhado entre processos e reinícios (contadores de limite, estado do OAuth da OpenRouter etc.):
#   REDIS_URL definido -> Redis; senão em produção -> tabela `wtx_cache` no PostgreSQL; em DEBUG -> memória local.
if os.environ.get("REDIS_URL"):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": os.environ["REDIS_URL"]}}
elif DEBUG:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
else:
    CACHES = {
        "default": {
            "BACKEND": "apps.core.cache.AtomicDatabaseCache",
            "LOCATION": "wtx_cache",
            "OPTIONS": {"MAX_ENTRIES": 50000, "CULL_FREQUENCY": 4},
        }
    }
# Memória do processo, só para os limites genéricos que rodam em toda requisição (ver apps/core/throttles.py).
CACHES["local"] = {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "wtx-local"}

DRF_NUM_PROXIES = int(os.environ.get("DRF_NUM_PROXIES", "1"))

REST_FRAMEWORK = {
    "NUM_PROXIES": DRF_NUM_PROXIES,
    "DEFAULT_AUTHENTICATION_CLASSES": ("apps.core.authentication.FastJWTAuthentication",),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_THROTTLE_CLASSES": (
        "apps.core.throttles.LocalAnonRateThrottle",
        "apps.core.throttles.LocalUserRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "600/min",
        "login": "10/min",
        "password_reset": "5/hour",
        "email_verify": "20/hour",
        "email_resend": "5/hour",
        "privacy": "10/hour",
        "ai": "30/min",
        "ai_test": "6/min",
        "assistant": os.environ.get("ASSISTANT_RATE", "20/min"),
    },
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
}

# Login com Google: Client ID público do tipo "Aplicativo da Web" (Google Cloud Console). Vazio = botão desativado.
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "").strip()

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.environ.get("JWT_ACCESS_MINUTES", "15"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.environ.get("JWT_REFRESH_DAYS", "7"))),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

CELERY_BROKER_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", False)

# Como as execuções de IA são processadas:
#   "database": fila na própria tabela de execuções (PostgreSQL); threads de worker no processo web ou o comando
#               `run_ai_worker`. Não exige Redis nem serviço extra (funciona no Render grátis).
#   "celery":   Celery + Redis (padrão quando REDIS_URL existe).
AI_EXECUTION_BACKEND = os.environ.get("AI_EXECUTION_BACKEND", "celery" if os.environ.get("REDIS_URL") else "database")
AI_BACKGROUND_WORKER = env_bool("AI_BACKGROUND_WORKER", True)  # threads de worker dentro do processo web
AI_WORKER_THREADS = int(os.environ.get("AI_WORKER_THREADS", "2"))
AI_STALE_SECONDS = int(os.environ.get("AI_STALE_SECONDS", "120"))  # sem batimento por tanto tempo = worker morreu

# --- Inteligência artificial ---
# Provedor simulado ("Simulado, sem custo"): útil para desenvolvimento e testes. Em produção, deixe desligado
# para que nenhuma empresa receba respostas simuladas por engano.
AI_ALLOW_MOCK = env_bool("AI_ALLOW_MOCK", DEBUG)
# Executa a orquestração dentro da própria requisição (sem worker Celery). Apenas desenvolvimento e testes.
AI_RUN_INLINE = env_bool("AI_RUN_INLINE", False)
# Modos em que o Master gasta uma chamada de IA só para planejar quais especialistas usar. Nos demais, um roteamento
# por palavras-chave decide na hora (economiza uma ida completa ao provedor, normalmente 2-6 s).
# Para voltar ao plano por IA em todos os modos colaborativos: AI_LLM_PLAN_MODES=collaborative,deep
AI_LLM_PLAN_MODES = {m.strip() for m in os.environ.get("AI_LLM_PLAN_MODES", "deep").split(",") if m.strip()}
AI_REQUEST_TIMEOUT = int(os.environ.get("AI_REQUEST_TIMEOUT", "60"))
# Teto de tokens (entrada + saída) de uma única execução, para evitar custos descontrolados.
AI_MAX_TOKENS_PER_EXECUTION = int(os.environ.get("AI_MAX_TOKENS_PER_EXECUTION", "60000"))
AI_MAX_CALLS_PER_EXECUTION = int(os.environ.get("AI_MAX_CALLS_PER_EXECUTION", "12"))

# --- IA da WTX: a plataforma fornece a IA e o cliente não precisa configurar chave nem modelo ---
# Usa as mesmas chaves do assistente (ANTHROPIC_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY). O uso de cada empresa
# fica limitado pela franquia mensal de tokens do plano. Chaves próprias da empresa, quando houver, têm prioridade.
WTX_AI_ENABLED = env_bool("WTX_AI_ENABLED", False)
WTX_AI_PROVIDER_ORDER = [p.strip() for p in os.environ.get("WTX_AI_PROVIDER_ORDER", "anthropic,openai,gemini").split(",") if p.strip()]
WTX_AI_KEYS = {
    "anthropic": os.environ.get("ANTHROPIC_API_KEY", ""),
    "openai": os.environ.get("OPENAI_API_KEY", ""),
    "gemini": os.environ.get("GEMINI_API_KEY", ""),
}
# Opcional: trocar o modelo usado pela IA da WTX em cada provedor (vazio = padrão do provedor).
WTX_AI_MODELS = {code: os.environ.get(f"WTX_AI_MODEL_{code.upper()}", "") for code in WTX_AI_KEYS}

# --- Conectar com OpenRouter (login em vez de chave): o cliente autoriza e o uso sai dos créditos dele ---
OPENROUTER_AUTH_URL = "https://openrouter.ai/auth"
OPENROUTER_KEYS_URL = "https://openrouter.ai/api/v1/auth/keys"
# "openrouter/auto" deixa o OpenRouter escolher o melhor modelo para cada pedido.
OPENROUTER_DEFAULT_MODEL = os.environ.get("OPENROUTER_DEFAULT_MODEL", "openrouter/auto")
# Nome e endereço exibidos ao cliente no OpenRouter e enviados nos cabeçalhos de atribuição.
OPENROUTER_APP_NAME = os.environ.get("OPENROUTER_APP_NAME", "WTX Intelligence")
OPENROUTER_APP_URL = os.environ.get("OPENROUTER_APP_URL", "")

# --- Busca semântica (embeddings do Gemini) ---
# Os trechos dos documentos são enviados ao Google para gerar vetores; por isso fica desligado até a WTX decidir (privacidade/contrato).
EMBEDDINGS_ENABLED = env_bool("EMBEDDINGS_ENABLED", False)
EMBEDDINGS_API_KEY = os.environ.get("EMBEDDINGS_API_KEY", "") or os.environ.get("GEMINI_API_KEY", "")
EMBEDDINGS_MODEL = os.environ.get("EMBEDDINGS_MODEL", "gemini-embedding-001")
EMBEDDINGS_DIMENSIONS = int(os.environ.get("EMBEDDINGS_DIMENSIONS", "768"))
EMBEDDINGS_MIN_SCORE = float(os.environ.get("EMBEDDINGS_MIN_SCORE", "0.45"))

# --- Cobrança (Mercado Pago, assinaturas/preapproval) ---
MERCADOPAGO_ACCESS_TOKEN = os.environ.get("MERCADOPAGO_ACCESS_TOKEN", "")
MERCADOPAGO_WEBHOOK_SECRET = os.environ.get("MERCADOPAGO_WEBHOOK_SECRET", "")
MERCADOPAGO_API_BASE = os.environ.get("MERCADOPAGO_API_BASE", "https://api.mercadopago.com")
# URL pública HTTPS do webhook (…/api/billing/mercadopago/webhook/) e página para onde o cliente volta após pagar.
BILLING_NOTIFICATION_URL = os.environ.get("BILLING_NOTIFICATION_URL", "")
BILLING_BACK_URL = os.environ.get("BILLING_BACK_URL", "http://localhost:5173/plano")
# Dias de tolerância após a próxima cobrança prevista, caso uma notificação demore ou se perca.
BILLING_GRACE_DAYS = int(os.environ.get("BILLING_GRACE_DAYS", "3"))

# --- Assistente do site (chatbot público) ---
ASSISTANT_ENABLED = env_bool("ASSISTANT_ENABLED", False)
# Slug da empresa (tenant) dona do site: recebe os leads no CRM e fornece a base de conhecimento.
ASSISTANT_TENANT_SLUG = os.environ.get("ASSISTANT_TENANT_SLUG", "")
ASSISTANT_ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("ASSISTANT_ALLOWED_ORIGINS", "").split(",") if o.strip()]
ASSISTANT_PROVIDER_ORDER = [p.strip() for p in os.environ.get("ASSISTANT_PROVIDER_ORDER", "anthropic,openai,gemini").split(",") if p.strip()]
ASSISTANT_KEYS = {
    "anthropic": os.environ.get("ANTHROPIC_API_KEY", ""),
    "openai": os.environ.get("OPENAI_API_KEY", ""),
    "gemini": os.environ.get("GEMINI_API_KEY", ""),
}
ASSISTANT_MODELS = {
    "anthropic": os.environ.get("ASSISTANT_MODEL_ANTHROPIC", ""),
    "openai": os.environ.get("ASSISTANT_MODEL_OPENAI", ""),
    "gemini": os.environ.get("ASSISTANT_MODEL_GEMINI", ""),
}
ASSISTANT_DAILY_CALL_LIMIT = int(os.environ.get("ASSISTANT_DAILY_CALL_LIMIT", "3000"))
ASSISTANT_COOLDOWN_AUTH = int(os.environ.get("ASSISTANT_COOLDOWN_AUTH", "600"))   # crédito/chave
ASSISTANT_COOLDOWN_RATE = int(os.environ.get("ASSISTANT_COOLDOWN_RATE", "60"))    # limite/queda
ASSISTANT_COOLDOWN_ERROR = int(os.environ.get("ASSISTANT_COOLDOWN_ERROR", "120"))

# Chave Fernet para credenciais armazenadas (API keys dos provedores de IA).
CREDENTIALS_ENCRYPTION_KEY = os.environ.get("CREDENTIALS_ENCRYPTION_KEY", "")

WHATSAPP_APP_SECRET = os.environ.get("WHATSAPP_APP_SECRET", "")
WHATSAPP_VERIFY_TOKEN = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
# Token de acesso da WhatsApp Cloud API (envio). Um único token de sistema da conta Meta da WTX; o número de cada empresa vem de WHATSAPP_TENANT_PHONE_IDS.
WHATSAPP_ACCESS_TOKEN = os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
try:
    WHATSAPP_TENANT_PHONE_IDS = json.loads(os.environ.get("WHATSAPP_TENANT_PHONE_IDS", "{}"))
    if not isinstance(WHATSAPP_TENANT_PHONE_IDS, dict):
        raise ValueError("mapping must be a JSON object")
except ValueError as exc:
    raise RuntimeError("WHATSAPP_TENANT_PHONE_IDS deve ser um objeto JSON phone_number_id → company_id.") from exc

if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False  # subdomínios dos sites dos clientes não devem herdar
    SESSION_COOKIE_HTTPONLY = True
    SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

# E-mail de recuperação de senha. Em produção, configure SMTP por variáveis de ambiente.
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend")
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "WTX Intelligence <no-reply@localhost>")
PASSWORD_RESET_FRONTEND_URL = os.environ.get("PASSWORD_RESET_FRONTEND_URL", "")

# Mensagens (e-mail e SMS) para os clientes das empresas. Credenciais só aqui (variáveis do Render), nunca no banco.
# E-mail sai pelo EMAIL_BACKEND acima (BrevoEmailBackend por HTTPS). SMS: SMS_PROVIDER = twilio | brevo | console (só DEBUG).
MESSAGING = {
    "PUBLIC_URL": os.environ.get("PUBLIC_API_URL") or os.environ.get("RENDER_EXTERNAL_URL", ""),  # base do link de descadastro
    "BACKGROUND_WORKER": env_bool("MESSAGING_BACKGROUND_WORKER", True),
    "SMS_PROVIDER": os.environ.get("SMS_PROVIDER", "console"),
    "TWILIO_ACCOUNT_SID": os.environ.get("TWILIO_ACCOUNT_SID", ""),
    "TWILIO_AUTH_TOKEN": os.environ.get("TWILIO_AUTH_TOKEN", ""),
    "TWILIO_FROM": os.environ.get("TWILIO_FROM", ""),
    "BREVO_API_KEY": BREVO_API_KEY,
    "BREVO_SMS_SENDER": os.environ.get("BREVO_SMS_SENDER", "WTX")[:11],
    "EMAIL_PER_MINUTE": int(os.environ.get("EMAIL_PER_MINUTE", "60")),
    "SMS_PER_MINUTE": int(os.environ.get("SMS_PER_MINUTE", "30")),
    "EMAIL_DAILY_LIMIT": int(os.environ.get("MESSAGING_EMAIL_DAILY_LIMIT", "500")),  # por empresa, por dia
    "SMS_DAILY_LIMIT": int(os.environ.get("MESSAGING_SMS_DAILY_LIMIT", "100")),
    "MAX_ATTEMPTS": int(os.environ.get("MESSAGING_MAX_ATTEMPTS", "3")),
}
