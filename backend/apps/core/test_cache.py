"""O cache compartilhado em banco: contagens atômicas, persistentes e visíveis entre processos."""
import os
import threading

import pytest
from asgiref.local import Local
from django.core.cache import caches
from django.db import connection

DB_CACHE = {
    "default": {"BACKEND": "apps.core.cache.AtomicDatabaseCache", "LOCATION": "wtx_cache"},
    "local": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "wtx-local"},
}


@pytest.fixture
def dbcache(settings, db):
    settings.CACHES = DB_CACHE  # o pytest-django dispara setting_changed e o Django recarrega os caches
    yield caches["default"]
    caches["default"].clear()


def fresh_process_view():
    """Uma conexão de cache nova, como a que um processo recém-iniciado (após deploy/reinício) criaria."""
    return caches.create_connection("default")


def test_migration_creates_the_cache_table(db):
    assert "wtx_cache" in connection.introspection.table_names()


def test_counters_survive_a_restart(dbcache):
    dbcache.add("limite:teste", 0, 300)
    assert dbcache.incr("limite:teste") == 1
    assert dbcache.incr("limite:teste") == 2
    reborn = fresh_process_view()  # "reinício": nada da memória do processo anterior existe
    assert reborn.get("limite:teste") == 2
    assert reborn.incr("limite:teste") == 3


def test_plan_rate_limit_is_not_reset_by_a_restart(dbcache, db):
    from apps.billing.limits import PlanRateThrottle
    from apps.billing.models import Plan
    from apps.core.testing import make_company, make_user

    from apps.accounts.models import User

    company = make_company("Persistente", plan="starter")
    make_user(company, "p@p.test")
    Plan.objects.filter(code="starter").update(rate_limit_per_minute=2)
    user = User.objects.select_related("company").get(email="p@p.test")  # carrega o plano já alterado

    class Req:
        pass

    req = Req()
    req.user = user
    assert PlanRateThrottle().allow_request(req, None) is True
    assert PlanRateThrottle().allow_request(req, None) is True
    # reinício: o contador do minuto corrente continua valendo e a terceira chamada é barrada
    caches._connections = Local()
    assert PlanRateThrottle().allow_request(req, None) is False


def test_commercial_limits_live_in_the_database_not_in_cache(db):
    """Saldo de tokens e limites do plano são linhas no banco: reiniciar o servidor não os altera."""
    from apps.billing import tokens
    from apps.core.testing import make_company

    company = make_company("Saldo", plan="starter")
    before = tokens.balance(company)
    caches["default"].clear()
    assert tokens.balance(company) == before and before > 0


@pytest.mark.skipif("sqlite" in os.environ.get("DATABASE_URL", "sqlite"), reason="concorrência real só vale em PostgreSQL")
@pytest.mark.django_db(transaction=True)
def test_incr_is_atomic_under_concurrency(settings):
    settings.CACHES = DB_CACHE
    caches._connections = Local()
    caches["default"].add("conc", 0, 300)
    errors = []

    def hit():
        try:
            for _ in range(25):
                caches["default"].incr("conc")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=hit) for _ in range(8)]
    [t.start() for t in threads]
    [t.join(timeout=90) for t in threads]
    assert not errors, errors
    assert caches["default"].get("conc") == 200  # nenhuma contagem perdida


def test_generic_throttles_stay_in_local_memory_and_do_not_query_the_database(dbcache, db, django_assert_num_queries):
    """Os limites anon/user rodam em toda requisição: não podem gerar consultas ao cache em banco."""
    from rest_framework.test import APIRequestFactory

    from apps.core.throttles import LocalAnonRateThrottle

    request = APIRequestFactory().get("/api/x/")
    request.user = type("Anon", (), {"is_authenticated": False})()
    throttle = LocalAnonRateThrottle()
    with django_assert_num_queries(0):
        throttle.allow_request(request, None)
    assert throttle.cache is caches["local"] and not caches["default"].get(throttle.get_cache_key(request, None))


def test_scoped_login_throttle_uses_the_shared_cache(dbcache, client):
    """O limite de login é compartilhado e persistente: depois de esgotado, vale também para um 'processo novo'."""
    body = {"email": "ninguem@x.test", "password": "errada"}
    codes = [client.post("/api/auth/login/", body, content_type="application/json").status_code for _ in range(12)]
    assert 429 in codes
    caches._connections = Local()  # reinício
    assert client.post("/api/auth/login/", body, content_type="application/json").status_code == 429
