from rest_framework.pagination import PageNumberPagination


class PaginationReglable(PageNumberPagination):
    """20 lignes par défaut ; `?page_size=` permet à un écran de lire une liste entière en peu d'appels."""
    page_size_query_param = 'page_size'
    max_page_size = 500
