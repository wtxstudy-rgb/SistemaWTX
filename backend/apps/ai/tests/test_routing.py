from apps.ai.routing import compute_waves, heuristic_agents, heuristic_plan, parse_plan

ALLOWED = ["analyst", "strategist", "creative", "security"]


def test_parse_plan_filters_and_limits():
    raw = 'texto {"agents":[{"agent":"analyst","task":"t","uses":["ghost","analyst"]},{"agent":"hacker","task":"x"},{"agent":"creative","task":"c","uses":["analyst"]},{"agent":"analyst","task":"dup"}]} fim'
    plan = parse_plan(raw, ALLOWED, 4)
    assert [p["agent"] for p in plan] == ["analyst", "creative"]
    assert plan[0]["uses"] == [] and plan[1]["uses"] == ["analyst"]
    assert len(parse_plan(raw, ALLOWED, 1)) == 1


def test_parse_plan_invalid_returns_none():
    for raw in ["sem json", "{quebrado", '{"agents": "x"}', '{"agents": [{"agent": "hacker"}]}']:
        assert parse_plan(raw, ALLOWED, 4) is None


def test_waves_respect_dependencies():
    plan = [{"agent": "creative", "task": "", "uses": ["analyst"]}, {"agent": "analyst", "task": "", "uses": []}, {"agent": "security", "task": "", "uses": []}]
    waves = [[p["agent"] for p in w] for w in compute_waves(plan)]
    assert waves == [["analyst", "security"], ["creative"]]


def test_waves_break_cycles():
    plan = [{"agent": "analyst", "task": "", "uses": ["strategist"]}, {"agent": "strategist", "task": "", "uses": ["analyst"]}]
    waves = compute_waves(plan)
    assert sum(len(w) for w in waves) == 2


def test_heuristics():
    assert "security" in heuristic_agents("Há risco de vazamento de senha?")
    assert heuristic_agents("bom dia") == ["strategist"]
    plan = heuristic_plan("campanha de marketing para vendas", 4)
    assert {p["agent"] for p in plan} >= {"creative", "strategist"}
