import json
import re

from apps.ai import routing

from .base import ChatResult, Provider, ProviderUnavailable

PLAN_MARKER = "[[WTX_PLAN]]"
SIMULATED = "**[SIMULADO]** Nenhum provedor de IA real foi consultado. Esta resposta é fictícia e serve apenas para testar o fluxo."


def _estimate(text: str) -> int:
    return max(1, len(text) // 4)


class MockProvider(Provider):
    """Provedor de demonstração e de testes: determinístico, gratuito e sempre identificado como simulado.

    O modelo `wtx-mock-fail` sempre falha, para testar o fallback entre provedores.
    """

    code = "mock"
    label = "Simulado (sem custo)"
    default_model = "wtx-mock-1"
    needs_key = False

    def chat(self, *, api_key, model, system, user, max_tokens):
        if model == "wtx-mock-fail":
            raise ProviderUnavailable("Falha simulada do provedor.")

        if PLAN_MARKER in system:
            question = user.split("Pergunta do usuário:", 1)[-1].strip().split("\n\n", 1)[0]
            allowed = re.findall(r"^- (\w+):", system.split("Agentes disponíveis:", 1)[-1], re.MULTILINE)
            plan = [p for p in routing.heuristic_plan(question) if not allowed or p["agent"] in allowed]
            text = json.dumps({"intent": "simulado", "agents": plan}, ensure_ascii=False)
        else:
            who = re.search(r"Você é o (WTX [A-Z]+)", system)
            task = user.split("Sua tarefa:", 1)[-1].strip()[:240]
            text = f"{SIMULATED}\n\n**{who.group(1) if who else 'WTX'}** — tarefa recebida: {task}"
        return ChatResult(text=text, input_tokens=_estimate(system + user), output_tokens=_estimate(text), model=model)
