"""Cache compartilhado e persistente no PostgreSQL, para quando não há Redis.

Guarda contadores de limite de requisições, limite diário do chatbot, estado do login com OpenRouter etc.
Ao contrário do cache em memória, vale para todos os processos e sobrevive a reinícios e deploys.
"""
from django.core.cache.backends.db import DatabaseCache
from django.db import connections, router, transaction


class AtomicDatabaseCache(DatabaseCache):
    """`incr` atômico: o Django faz ler-e-gravar sem trava, o que perderia contagens com requisições simultâneas."""

    def incr(self, key, delta=1, version=None):
        made_key = self.make_and_validate_key(key, version=version)
        db = router.db_for_write(self.cache_model_class)
        table = connections[db].ops.quote_name(self._table)
        with transaction.atomic(using=db):
            if connections[db].features.has_select_for_update:
                # Trava a linha até o fim da transação: incrementos simultâneos entram na fila em vez de se perderem.
                with connections[db].cursor() as cursor:
                    # Seguro: a tabela vem de CACHES (confiável) e é escapada por quote_name; a chave é parâmetro.
                    cursor.execute(f"SELECT cache_key FROM {table} WHERE cache_key = %s FOR UPDATE", [made_key])  # noqa: S608  # nosec B608
            return super().incr(key, delta=delta, version=version)
