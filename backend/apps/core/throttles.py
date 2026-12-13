"""Limites genéricos de requisições (anon/user) em memória local.

Eles rodam em TODA requisição; no cache em banco cada uma custaria vários SELECTs/INSERTs. São apenas proteção contra
enxurrada, então valem por processo. Os contadores que precisam sobreviver a reinícios e valer para todos os processos
(login, recuperação de senha, IA, chatbot público, limites por plano) usam o cache compartilhado `default`.
"""
from django.core.cache import caches
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class _Local:
    @property
    def cache(self):
        return caches["local"]


class LocalAnonRateThrottle(_Local, AnonRateThrottle):
    pass


class LocalUserRateThrottle(_Local, UserRateThrottle):
    pass
