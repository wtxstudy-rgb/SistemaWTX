"""Valida as configurações de produção em subprocessos isolados (sem tocar em nenhum banco)."""
import os
import subprocess
import sys
from pathlib import Path

from cryptography.fernet import Fernet

BACKEND = Path(__file__).resolve().parents[2]
SECRET = "k" * 20 + "Zq9" * 10  # 50 caracteres


def valid_env(**extra):
    env = {
        "PATH": os.environ.get("PATH", ""),
        "DJANGO_SECRET_KEY": SECRET,
        "DJANGO_ALLOWED_HOSTS": "api.exemplo.com.br",
        "DATABASE_URL": "postgresql://usuario:senha@db.exemplo.com/wtx",
        "CREDENTIALS_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "CORS_ALLOWED_ORIGINS": "https://app.exemplo.com.br",
    }
    env.update(extra)
    return env


def run(code, env):
    return subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=60)


SHOW = (
    "import json;from django.conf import settings as s;"
    "print(json.dumps({'debug':s.DEBUG,'ssl':s.SECURE_SSL_REDIRECT,'inline':s.AI_RUN_INLINE,'hosts':s.ALLOWED_HOSTS,"
    "'mock':s.AI_ALLOW_MOCK,'mod':s.SETTINGS_MODULE,'cache':s.CACHES['default']['BACKEND'],'hsts':s.SECURE_HSTS_SECONDS}))"
)


def test_wsgi_uses_production_when_not_debug():
    r = run("import config.wsgi;" + SHOW, valid_env(RENDER_EXTERNAL_HOSTNAME="wtx.onrender.com"))
    assert r.returncode == 0, r.stderr[-600:]
    import json

    d = json.loads(r.stdout.strip().splitlines()[-1])
    assert d["mod"] == "config.production" and d["debug"] is False and d["ssl"] is True
    assert d["cache"] == "apps.core.cache.AtomicDatabaseCache"  # sem Redis: cache compartilhado e persistente no banco
    assert d["inline"] is False and d["mock"] is False and d["hsts"] >= 31536000
    assert "api.exemplo.com.br" in d["hosts"] and "wtx.onrender.com" in d["hosts"]


def test_missing_variables_are_all_listed_and_no_value_leaks():
    secret_like = "senha-super-secreta-que-nao-pode-vazar"
    env = {"PATH": os.environ["PATH"], "DJANGO_SECRET_KEY": secret_like, "DATABASE_URL": "sqlite:///x.db"}
    r = run("import config.wsgi", env)
    assert r.returncode != 0
    err = r.stderr
    for name in ("DJANGO_ALLOWED_HOSTS", "CREDENTIALS_ENCRYPTION_KEY", "CORS_ALLOWED_ORIGINS", "50 caracteres", "PostgreSQL"):
        assert name in err, name
    assert secret_like not in err and "sqlite:///x.db" not in err


def test_debug_flag_selects_development_settings():
    r = run("import config.wsgi;" + SHOW, {"PATH": os.environ["PATH"], "DJANGO_DEBUG": "true"})
    assert r.returncode == 0, r.stderr[-400:]
    assert '"mod": "config.settings"' in r.stdout


def test_debug_is_refused_on_render():
    r = run("import config.settings", {"PATH": os.environ["PATH"], "DJANGO_DEBUG": "true", "RENDER": "true"})
    assert r.returncode != 0 and "Render" in r.stderr


def test_plain_http_cors_origin_is_rejected():
    r = run("import config.wsgi", valid_env(CORS_ALLOWED_ORIGINS="http://app.exemplo.com.br"))
    assert r.returncode != 0 and "HTTPS" in r.stderr


def test_wildcard_host_is_rejected():
    r = run("import config.wsgi", valid_env(DJANGO_ALLOWED_HOSTS="*"))
    assert r.returncode != 0 and "sem '*'" in r.stderr


def test_redis_is_used_when_available():
    r = run("import config.wsgi;" + SHOW, valid_env(REDIS_URL="redis://localhost:6379/1"))
    assert r.returncode == 0, r.stderr[-400:]
    assert "RedisCache" in r.stdout
