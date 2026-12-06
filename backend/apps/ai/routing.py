"""Roteamento por palavras-chave: rede de segurança quando o plano do Master não puder ser lido, e base do provedor simulado."""
import json
import re

KEYWORDS = {
    "analyst": ["dado", "número", "numero", "relatório", "relatorio", "métrica", "metrica", "taxa", "conversão", "conversao",
                "quantos", "quantas", "desempenho", "indicador", "kpi", "receita", "faturamento", "análise", "analise"],
    "developer": ["código", "codigo", "api", "bug", "banco de dados", "programar", "programação", "site", "sistema",
                  "python", "react", "javascript", "sql", "servidor", "deploy"],
    "strategist": ["estratégia", "estrategia", "vendas", "vender", "crescer", "crescimento", "aumentar", "plano",
                   "mercado", "preço", "preco", "decisão", "decisao", "concorrência", "negócio", "negocio", "lucro"],
    "creative": ["marketing", "campanha", "conteúdo", "conteudo", "post", "anúncio", "anuncio", "copy", "instagram",
                 "divulgar", "slogan", "marca", "comunicação", "comunicacao", "ideia"],
    "researcher": ["pesquisar", "pesquisa", "comparar", "comparação", "concorrente", "tendência", "tendencia", "benchmark"],
    "security": ["segurança", "seguranca", "privacidade", "lgpd", "vulnerabilidade", "risco", "senha", "vazamento", "criptografia"],
}

# Quem precisa dos resultados de quem (apenas dentro do plano). Criativo se apoia na estratégia e nos dados.
DEFAULT_USES = {"creative": ["strategist", "analyst", "researcher"]}


def heuristic_agents(question: str, limit: int = 4) -> list[str]:
    text = question.lower()
    scored = []
    for agent, words in KEYWORDS.items():
        hits = sum(1 for w in words if w in text)
        if hits:
            scored.append((hits, agent))
    scored.sort(key=lambda x: -x[0])
    chosen = [agent for _, agent in scored][:limit]
    return chosen or ["strategist"]


def heuristic_plan(question: str, limit: int = 4) -> list[dict]:
    agents = heuristic_agents(question, limit)
    return [
        {"agent": a, "task": f"Analise a solicitação sob a sua especialidade: {question[:300]}",
         "uses": [u for u in DEFAULT_USES.get(a, []) if u in agents]}
        for a in agents
    ]


def parse_plan(raw: str, allowed: list[str], limit: int) -> list[dict] | None:
    """Lê o JSON do Master. Devolve None se estiver ilegível; filtra agentes não permitidos e dependências inválidas."""
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return None
    items = data.get("agents") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return None

    plan, seen = [], set()
    for item in items:
        if not isinstance(item, dict):
            continue
        agent = str(item.get("agent", "")).strip().lower()
        if agent not in allowed or agent in seen:
            continue
        seen.add(agent)
        task = str(item.get("task", "")).strip()[:500]
        uses = item.get("uses") if isinstance(item.get("uses"), list) else []
        plan.append({"agent": agent, "task": task or "Analise a solicitação sob a sua especialidade.", "uses": [str(u) for u in uses]})
        if len(plan) >= limit:
            break
    if not plan:
        return None
    names = {p["agent"] for p in plan}
    for p in plan:
        p["uses"] = [u for u in p["uses"] if u in names and u != p["agent"]]
    return plan


def compute_waves(plan: list[dict]) -> list[list[dict]]:
    """Agrupa o plano em ondas: dentro de uma onda os agentes rodam em paralelo; a seguinte recebe os resultados anteriores."""
    remaining = {p["agent"]: p for p in plan}
    done: set[str] = set()
    waves: list[list[dict]] = []
    while remaining:
        ready = [p for p in remaining.values() if all(u in done for u in p["uses"])]
        if not ready:  # ciclo de dependências: quebra as dependências restantes em vez de travar
            ready = list(remaining.values())
            for p in ready:
                p["uses"] = [u for u in p["uses"] if u in done]
        order = {p["agent"]: i for i, p in enumerate(plan)}
        ready.sort(key=lambda p: order[p["agent"]])
        waves.append(ready)
        for p in ready:
            done.add(p["agent"])
            del remaining[p["agent"]]
    return waves
