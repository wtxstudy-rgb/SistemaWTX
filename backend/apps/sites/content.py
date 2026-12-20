"""Conteúdo inicial do site: modelo pronto (sem IA) e geração com IA, sempre validada pelo esquema."""
import json
import re
from decimal import Decimal

from django.utils import timezone

from .schema import clean_content


class GenerationUnavailable(Exception):
    """A IA não pôde gerar o site agora. A mensagem é segura para mostrar ao cliente."""


def default_content(name, description="", business=None):
    """Modelo pronto, sem IA. Só afirma o que o cliente informou: sem promessas, prazos ou números inventados."""
    business = {**{"name": name, "tagline": "", "phone": "", "whatsapp": "", "email": "", "address": "", "hours": ""}, **(business or {})}
    about = description.strip() or f"Conte aqui quem está por trás da {name}, o que vocês fazem e para quem."
    return clean_content(
        {
            "business": business,
            "sections": [
                {"type": "hero", "headline": name, "subheadline": business["tagline"] or "Fale com a gente e conte o que você precisa.", "cta_label": "Falar com a equipe", "cta_target": "contact"},
                {"type": "about", "title": "Quem somos", "text": about[:1500]},
                {
                    "type": "services",
                    "title": "Serviços",
                    "items": [
                        {"name": "Primeiro atendimento", "description": "Você conta o que precisa e a gente explica as opções.", "price": ""},
                        {"name": "Orçamento", "description": "Edite este item com o seu principal serviço e o que está incluído.", "price": ""},
                        {"name": "Acompanhamento", "description": "Edite este item com o que vem depois da entrega.", "price": ""},
                    ],
                },
                {"type": "contact", "title": "Fale com a gente", "text": "Deixe seu contato e responderemos assim que possível.", "show_form": True},
            ],
        }
    )


# Regras de redação contra o "texto com cara de IA" (inspiradas no Hallmark e no Unslop): específico em vez de genérico,
# nada de clichê, nada de fato inventado, títulos curtos.
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200d]")


def deslop(content):
    """Limpa marcas típicas de texto gerado por IA, em todo texto do site, sem mudar o significado:
    travessões viram vírgula, emojis saem, exclamações repetidas viram uma, espaços sobrando são removidos."""

    def fix(value):
        if isinstance(value, str):
            value = _EMOJI.sub("", value)
            value = re.sub(r"\s+[\u2014\u2013]\s+", ", ", value)
            value = re.sub(r"[\u2014\u2013]", ", ", value)
            value = re.sub(r"!{2,}", "!", value)
            value = re.sub(r"[ \t]{2,}", " ", value)
            return re.sub(r",\s*,", ",", value).strip()
        if isinstance(value, list):
            return [fix(v) for v in value]
        if isinstance(value, dict):
            return {k: (v if k in ("id", "type", "cta_target") else fix(v)) for k, v in value.items()}
        return value

    return fix(content)


SYSTEM_PROMPT = """Você escreve os textos do site de uma pequena empresa brasileira, em português do Brasil. O texto precisa soar como o dono falando com um cliente, não como anúncio genérico nem como texto de IA.
Responda SOMENTE com um objeto JSON válido, sem comentários e sem blocos de código.
Formato:
{"business": {"tagline": "frase curta"},
 "sections": [
  {"type": "hero", "headline": "...", "subheadline": "...", "cta_label": "...", "cta_target": "contact"},
  {"type": "about", "title": "...", "text": "..."},
  {"type": "services", "title": "...", "items": [{"name": "...", "description": "...", "price": ""}]},
  {"type": "benefits", "title": "...", "items": [{"title": "...", "text": "..."}]},
  {"type": "faq", "title": "...", "items": [{"question": "...", "answer": "..."}]},
  {"type": "contact", "title": "...", "text": "...", "show_form": true}
 ]}
Regras de formato: use apenas esses tipos; de 3 a 6 itens por lista; texto puro, sem HTML nem Markdown; cta_target é "contact", "whatsapp" ou "phone".
Regras de verdade: NÃO invente telefone, endereço, e-mail, horário, preço, prazo, garantia, prêmio, anos de mercado, número de clientes, nem depoimentos. Use só o que o dono contou. Se faltar informação, escreva menos, em vez de preencher com promessa. Se não souber o preço, deixe "price" vazio. Não crie seção de depoimentos.
Regras de estilo (as que mais denunciam texto de IA):
- O título principal diz o que a empresa faz e para quem, em até 7 palavras, sem o nome da empresa repetido sem necessidade. A frase de apoio tem uma frase, de até 16 palavras.
- Seja específico: cite o serviço, o bairro ou cidade, o tipo de cliente, quando o dono informou. Prefira verbos e fatos a adjetivos.
- Proibido: travessão (— ou –), emoji, ponto de exclamação, texto em maiúsculas e clichês como "soluções inovadoras", "excelência", "qualidade e compromisso", "tecnologia de ponta", "levar seu negócio ao próximo nível", "somos referência", "seja bem-vindo", "sua satisfação é nossa prioridade", "personalizado para você".
- Botão com ação concreta ("Agendar uma avaliação", "Pedir orçamento"), nunca "Saiba mais" ou "Clique aqui".
- Títulos de seção curtos, em minúsculas com a primeira maiúscula. Não termine todas as seções com a mesma estrutura nem repita a mesma ideia em seções diferentes.
- Parágrafos curtos, no máximo 450 palavras no site inteiro."""


def _extract_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("sem JSON")
    return json.loads(text[start : end + 1])


def _record_usage(company, user, candidate, result, ok, error=""):
    """Registra a chamada para ela contar na franquia de IA e aparecer no AI Control Center."""
    from apps.ai import pricing
    from apps.ai.models import AgentCode, AgentRun, Conversation, Execution, ExecutionStatus, Mode, ProviderCredential, RunStatus

    credential = ProviderCredential.objects.filter(pk=candidate.credential_id).first() if candidate.credential_id else None
    tokens_in = result.input_tokens if result else 0
    tokens_out = result.output_tokens if result else 0
    cost, known = pricing.estimate_cost(candidate.provider.code, candidate.model, tokens_in, tokens_out, credential)
    now = timezone.now()
    conversation = Conversation.objects.create(company=company, user=user, title="Gerador de site (automático)")
    execution = Execution.objects.create(
        company=company, conversation=conversation, user=user, mode=Mode.QUICK, question="Gerar rascunho do site da empresa",
        status=ExecutionStatus.COMPLETED if ok else ExecutionStatus.FAILED, total_input_tokens=tokens_in,
        total_output_tokens=tokens_out, total_cost_usd=Decimal(cost), started_at=now, finished_at=now, error=error[:500],
    )
    AgentRun.objects.create(
        company=company, execution=execution, agent=AgentCode.CREATIVE, phase="quick", step=0, task="Gerar site",
        status=RunStatus.COMPLETED if ok else RunStatus.FAILED, provider=candidate.provider.code, model=result.model if result else candidate.model,
        input_tokens=tokens_in, output_tokens=tokens_out, cost_usd=cost, cost_known=known, own_key=candidate.credential_id is not None, error=error[:500],
    )


def generate_with_ai(company, user, description, business):
    """Pede um rascunho à IA da empresa. Em qualquer falha levanta GenerationUnavailable (o chamador usa o modelo pronto)."""
    from apps.ai import services as ai
    from apps.ai.providers.base import ProviderError

    try:
        ai.check_monthly_limits(company)
    except ai.LimitExceeded as exc:
        raise GenerationUnavailable(str(exc))
    candidates = ai.candidates_for(company)
    if not candidates:
        raise GenerationUnavailable("Nenhum provedor de IA está ativo. Cadastre uma chave em AI Control Center.")

    prompt = f"Empresa: {business.get('name') or company.name}\nDescrição enviada pelo dono:\n{description.strip() or '(sem descrição; use um texto genérico e honesto)'}"
    last_error = "A IA não devolveu um site válido."
    for candidate in candidates:
        result = None
        try:
            result = candidate.provider.chat(api_key=candidate.api_key, model=candidate.model, system=SYSTEM_PROMPT, user=prompt, max_tokens=2500)
            data = _extract_json(result.text)
            if not isinstance(data, dict):
                raise ValueError("não é objeto")
            tagline = ((data.get("business") or {}).get("tagline") or "") if isinstance(data.get("business"), dict) else ""
            merged = {**business, "tagline": tagline or business.get("tagline", "")}
            content = clean_content({"business": merged, "sections": data.get("sections", [])}, lenient=True)
            content = clean_content(deslop(content), lenient=True)
            if not any(s["type"] == "hero" for s in content["sections"]):
                raise ValueError("sem destaque")
            _record_usage(company, user, candidate, result, True)
            return content
        except ProviderError as exc:
            last_error = str(exc) or last_error
            _record_usage(company, user, candidate, None, False, last_error)
        except (ValueError, TypeError, KeyError) as exc:
            last_error = "A IA respondeu fora do formato esperado."
            _record_usage(company, user, candidate, result, False, f"formato inválido: {exc}")
        except Exception as exc:  # validação do esquema (DRF) ou erro inesperado: nunca derruba a tela
            last_error = "A IA respondeu fora do formato esperado."
            _record_usage(company, user, candidate, result, False, f"conteúdo rejeitado: {type(exc).__name__}")
    raise GenerationUnavailable(last_error)
