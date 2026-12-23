from rest_framework.pagination import PageNumberPagination


class LargePagination(PageNumberPagination):
    """Para telas de agenda, que precisam de todos os itens de um dia ou semana."""

    page_size = 200
    page_size_query_param = "page_size"
    max_page_size = 500


class BoundedListPagination(PageNumberPagination):
    """Limita listas que antes devolviam TUDO, sem quebrar quem já espera uma lista simples.

    - Sem `?page=`: devolve uma lista (como antes), mas só com até `limit` itens (padrão 200, máximo 500). Os cabeçalhos
      `X-Total-Count` e `X-Truncated` dizem se havia mais. Com `tail = True` ficam os ÚLTIMOS itens (ex.: as mensagens
      mais recentes de uma conversa), sempre na ordem da consulta.
    - Com `?page=N`: paginação normal ({count, next, previous, results}), 25 por página.
    """

    page_size = 25
    default_limit = 200
    max_limit = 500
    tail = False

    def paginate_queryset(self, queryset, request, view=None):
        if self.page_query_param in request.query_params:
            self._plain = False
            return super().paginate_queryset(queryset, request, view)
        self._plain = True
        try:
            limit = int(request.query_params.get("limit", self.default_limit))
        except ValueError:
            limit = self.default_limit
        limit = max(1, min(limit, self.max_limit))
        self._total = queryset.count()
        self._truncated = self._total > limit
        if self.tail:
            return list(queryset[max(0, self._total - limit):])
        return list(queryset[:limit])

    def get_paginated_response(self, data):
        if not self._plain:
            return super().get_paginated_response(data)
        from rest_framework.response import Response

        return Response(data, headers={"X-Total-Count": str(self._total), "X-Truncated": "true" if self._truncated else "false"})

    def get_paginated_response_schema(self, schema):
        return schema


class BoundedTailListPagination(BoundedListPagination):
    tail = True
