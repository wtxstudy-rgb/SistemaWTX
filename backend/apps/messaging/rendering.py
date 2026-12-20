"""Preenchimento de modelos de mensagem.

De propósito NÃO usa o motor de templates do Django: quem edita o modelo é um usuário da empresa, e esse motor
deixaria o texto navegar por objetos (`{{ contact.company... }}`) e ler dados que não são dele. Aqui só existem
variáveis simples, com valores de texto montados pelo sistema.
"""
import html
import re

VARIABLE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")

# Variáveis que o usuário pode escrever nos modelos (mostradas na tela).
VARIABLES = {
    "nome": "Nome do contato",
    "primeiro_nome": "Primeiro nome do contato",
    "email": "E-mail do contato",
    "telefone": "Telefone do contato",
    "empresa": "Nome da sua empresa",
    "link_descadastro": "Link para o contato parar de receber mensagens",
}


def _clean(value) -> str:
    # Sem quebra de linha: evita injeção de cabeçalho no assunto do e-mail.
    return re.sub(r"[\r\n]+", " ", str(value or "")).strip()


def render(text: str, values: dict, *, escape_html: bool = False) -> str:
    def replace(match):
        value = _clean(values.get(match.group(1), ""))
        return html.escape(value) if escape_html else value

    return VARIABLE.sub(replace, text or "")


def uses_variable(text: str, name: str) -> bool:
    return any(m.group(1) == name for m in VARIABLE.finditer(text or ""))
