from rest_framework.pagination import PageNumberPagination


class LargePagination(PageNumberPagination):
    """Para telas de agenda, que precisam de todos os itens de um dia ou semana."""

    page_size = 200
    page_size_query_param = "page_size"
    max_page_size = 500
