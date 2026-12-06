import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    """O rate limiting usa o cache; sem limpar, os testes de login se bloqueiam entre si."""
    cache.clear()
    yield
    cache.clear()
