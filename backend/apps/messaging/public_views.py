"""Página pública de descadastro (sem login). O contato é identificado pelo token assinado do link."""
from django.core import signing
from django.http import HttpResponse, HttpResponseBadRequest
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt

from apps.crm.models import Contact

from .services import unsubscribe_contact
from .tokens import read_token

PAGE = """<!doctype html><html lang="pt-br"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>{title}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:420px;margin:15vh auto;padding:0 20px;color:#1a1a1a}}
button{{background:#1a1a1a;color:#fff;border:0;border-radius:8px;padding:12px 20px;font-size:16px;cursor:pointer}}</style></head>
<body>{body}</body></html>"""


def _page(title, body, status=200):
    response = HttpResponse(PAGE.format(title=title, body=body), status=status)
    response["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'"
    return response


@csrf_exempt  # POST de um clique dos clientes de e-mail (List-Unsubscribe-Post); o token assinado é a prova
@never_cache
def unsubscribe(request, token):
    try:
        contact_id = read_token(token)
    except signing.BadSignature:
        return HttpResponseBadRequest("Link inválido.")
    contact = Contact.objects.filter(pk=contact_id).first()
    if contact is None:
        return _page("Link inválido", "<h2>Link inválido</h2>", 404)
    if request.method == "POST":
        unsubscribe_contact(contact)
        return _page("Pronto", "<h2>Pronto!</h2><p>Você não receberá mais mensagens promocionais.</p>")
    # GET só pede confirmação: antivírus e pré-visualizadores de e-mail abrem links sem o destinatário querer.
    return _page(
        "Parar de receber mensagens",
        '<h2>Parar de receber mensagens?</h2><p>Confirme para não receber mais e-mails ou SMS promocionais.</p>'
        '<form method="post"><button type="submit">Confirmar</button></form>',
    )
