"""Rotas de teste local: /s/<endereço>/ serve o site publicado sem precisar de DNS. Desligadas em produção."""
from django.urls import path

from . import public


def page(request, subdomain):
    return public.serve(request, subdomain, path="/", home_url=f"/s/{subdomain}/", form_action=f"/s/{subdomain}/contato")


def contact(request, subdomain):
    return public.serve(request, subdomain, path="/contato", home_url=f"/s/{subdomain}/", form_action=f"/s/{subdomain}/contato")


urlpatterns = [
    path("s/<slug:subdomain>/", page),
    path("s/<slug:subdomain>/contato", contact),
]
