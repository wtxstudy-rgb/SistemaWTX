# PLANOS.md — Planos, tokens e preços da WTX (proposta para aprovação)

> **Status: valores aprovados pelo dono do produto e implementados** (Etapas 3 a 5, PR `feature/planos-tokens`). Os preços, limites, pesos e pacotes ficam no banco e podem ser ajustados no Django Admin (`Plans`, `Model weights`, `Token packages`) sem mexer no código.
>
> **Já funciona:** planos com preço mensal/anual, carteira de tokens com extrato imutável, pesos por modelo, bloqueio em 100% e alerta por e-mail em 80%/100%, pacotes extras (Mercado Pago), página `/planos`, saldo no menu e `/admin/inteligencia`.
> **Limites aplicados:** agentes ativos (impede ligar mais um acima do limite; quem já está ligado continua), contatos no CRM (bloqueia cadastro novo), base de conhecimento em MB, chamadas de IA por minuto por empresa, usuários e modelos liberados por plano. Nada existente é apagado ao atingir o limite.
> **Cupons:** cupom de tokens de bônus (criado no Django Admin, resgatado em `/planos`).
> **Ainda só informativo:** integrações (configuradas por variáveis de ambiente) e sites (hoje é 1 por empresa).
> **Não feito:** onboarding, white-label, API pública, central de ajuda, LGPD, desconto percentual em cupom (Etapa 6).
> Pesquisa feita em 12/12/2026. Câmbio de planejamento: **US$ 1 = R$ 5,70** (dólar entre R$ 5,56 e R$ 5,70 na semana). Os valores de concorrentes são públicos, mas parte veio de blogs de terceiros (marcado com ⚠) e deve ser reconferida no site oficial antes de qualquer decisão comercial.

---

## 1. Pesquisa de mercado (Etapa 1)

### 1.1 Comparativo

| Plataforma | Preço de entrada → topo | Como cobra a IA | Ponto que a WTX pode aprender |
|---|---|---|---|
| **HubSpot** ⚠ | US$ 20 → US$ 150 por usuário/mês (Starter → Enterprise) | **Créditos** mensais por plano (500 / 3.000 / 5.000). Não acumulam. Excedente US$ 0,01/crédito. Cada ação tem custo fixo (ex.: agente de atendimento = 50 créditos por conversa resolvida) | Tabela pública "ação → créditos"; pacote de capacidade antes de liberar excedente |
| **Intercom (Fin)** ⚠ | US$ 29 → US$ 132 por usuário/mês | **Por resultado**: US$ 0,99 por conversa resolvida | Cobrar pelo valor entregue, não pelo token |
| **Zendesk** ⚠ | ~US$ 115 por agente/mês (Suite Professional) | Por **resolução verificada**: US$ 1,50 (pacote) a US$ 2,00 (avulso) | Franquia pequena de resoluções por agente + excedente claro |
| **Kommo** | US$ 20 / 30 / 45 por usuário/mês | **Créditos de IA por usuário** (ex.: 2.250 no Pro). Expiram no mês. Agente de IA ≈ 15 créditos por resposta. Pacotes avulsos pré-pagos (mínimo 3 meses) | Planos Básico sem agente, Avançado com 3, Pro com 50; Copilot interno sem custo de crédito |
| **RD Station CRM** | Grátis (4 usuários) → R$ 65,70 → R$ 117,90 por usuário/mês no anual; Advanced sob consulta | Funções de IA por plano, **sem franquia numérica publicada** | Plano grátis como porta de entrada; add-ons avulsos (armazenamento a partir de R$ 22, automações R$ 35) |
| **Respond.io** ⚠ | US$ 79 → US$ 159 → US$ 279/mês (por faixa de contatos) | **Créditos de IA** (5.000 → 40.000), excedente US$ 15 por 1.000, **teto de 200%** da franquia | Teto rígido no excedente evita fatura surpresa |
| **Botpress** ⚠ | US$ 0 → 89 → 495 → 1.495/mês | **AI Spend**: custo do modelo repassado ao cliente, com US$ 5 grátis/mês | Repasse transparente do custo do modelo |
| **Zapier** | Free → US$ 19,99 (anual) → US$ 69 (anual) | Tarefas/atividades; excedente 1,25× (anual) ou 2,5× (mensal) do preço base; pausa em 3× a franquia | Excedente mais barato no plano anual; limite de pausa |
| **Digisac / Take Blip / Zenvia** (Brasil) | Preços não públicos na pesquisa feita | Sem informação pública confiável | Canais WhatsApp oficiais, fluxos e relatórios; WhatsApp cobrado à parte é padrão de mercado |

Fontes: [Kommo – preços de IA](https://www.kommo.com/br/blog/preco-kommo-ia/), [RD Station CRM](https://www.rdstation.com/precos-crm/), [HubSpot (via eesel)](https://www.eesel.ai/blog/hubspot-ai-pricing), [Intercom Fin (via Featurebase)](https://www.featurebase.app/blog/fin-ai-pricing.md), [Zendesk (via eesel)](https://www.eesel.ai/blog/zendesk-ai-pricing), [Respond.io (via eesel)](https://www.eesel.ai/pt/blog/precos-respond-io), [Botpress (via eesel)](https://www.eesel.ai/blog/botpress-pricing), [Zapier](https://zapier.com/pricing.md), [Digisac – comparativo](https://digisac.com.br/blog/10-melhores-plataformas-de-atendimento-em-2026). Não há cópia de texto nem de identidade visual: só estrutura e números públicos.

### 1.2 Padrões que o mercado converge

1. **Franquia mensal de créditos que expira** (HubSpot, Kommo, Respond.io). Quase todos fazem assim.
2. **Tabela pública de custo por ação** em vez de falar em "tokens" para o cliente final.
3. **Excedente com teto ou pacote pré-pago**, nunca ilimitado (Respond.io 200%, Zapier 3×).
4. **Recursos de IA mais caros só nos planos de cima** (agentes múltiplos, analista de IA, modelos premium).
5. **Desconto anual de 15–20%** (RD Station ~10% sobre o mensal listado; Intercom ~26%; Zapier ~33%).
6. Preço **por usuário** é o padrão; a WTX hoje é **por empresa com limite de usuários** — mais simples e mais barato para equipes de 3 a 15 pessoas.

### 1.3 O que implementar, priorizado (impacto × esforço)

| # | Item | Impacto | Esforço | Observação |
|---|---|---|---|---|
| 1 | Preços reais nos planos + anual | Alto | Baixo | Hoje todos os planos custam R$ 0 |
| 2 | Carteira de tokens com extrato imutável | Alto | Médio | Base de tudo; substitui a soma mensal do `AgentRun` |
| 3 | Pesos por modelo | Alto | Baixo | Protege a margem quando o cliente escolher modelo caro |
| 4 | Avisos em 80% e 100% + bloqueio | Alto | Baixo | Hoje só bloqueia |
| 5 | Página `/planos` com toggle mensal/anual | Alto | Médio | Conversão |
| 6 | Pacotes extras de tokens | Médio | Médio | Receita sem forçar upgrade |
| 7 | Painel `/admin/inteligencia` (MRR, churn, saúde) | Alto p/ o dono | Alto | Depende de 1 e 2 estarem prontos para ter dados úteis |
| 8 | Cupons e trial com franquia de boas-vindas | Médio | Baixo | Trial de 14 dias já existe |
| 9 | Notificações de saldo | Médio | Médio | Precisa de e-mail transacional em produção |
| 10 | White-label, API pública, central de ajuda | Baixo agora | Alto | Deixar para depois |

**Dependência técnica importante:** o Celery não roda em produção (usa `AI_RUN_INLINE` / modo eager). Renovação automática da carteira e alertas agendados precisam de um agendador. Opções, da mais simples à mais robusta: (a) renovar "preguiçosamente" na primeira chamada do ciclo (sem agendador); (b) cron do Render; (c) Celery worker + Redis. Recomendo **(a) agora** e (b) quando houver clientes pagantes.

---

## 2. Planos propostos (Etapa 2)

Nomes mantidos: **Starter**, **Professional** (destaque "Mais popular"), **Enterprise**.

### 2.1 Preços

| | Starter | **Professional** | Enterprise |
|---|---|---|---|
| Mensal | **R$ 149** | **R$ 449** | **R$ 1.499** |
| Anual (por mês) | R$ 119 | R$ 359 | R$ 1.199 |
| Anual (cobrança) | R$ 1.428 / ano | R$ 4.308 / ano | R$ 14.388 / ano |
| Desconto anual | 20% | 20% | 20% |
| Trial | 14 dias, 100 mil tokens de boas-vindas | 14 dias, 300 mil | 14 dias, 500 mil (sob contato) |

Referências de mercado (por empresa de 3 / 15 usuários, anual): RD Station CRM Basic ≈ R$ 197 / R$ 985 por mês; Kommo Pro ≈ US$ 135 / US$ 675 por mês. O preço fixo por empresa fica mais barato para equipes maiores. **Preços são ponto de partida** para você ajustar; ficam configuráveis no banco (campo `price_monthly` + novo `price_yearly`).

### 2.2 Limites e recursos

| | Starter | Professional | Enterprise |
|---|---|---|---|
| Usuários | 3 | 15 | 200 |
| Agentes de IA ativos | 1 | 5 | 25 |
| Contatos no CRM | 1.000 | 10.000 | 100.000 |
| Armazenamento da base de conhecimento (RAG) | 100 MB | 2 GB | 20 GB |
| Integrações ativas | 1 | 5 | Ilimitadas |
| Meu site (site builder) | — | 1 site | 5 sites |
| Atendimento, agenda | Básico | Sim | Sim |
| Automações, base de conhecimento, BI | — | Sim | Sim |
| Multiagentes, integrações customizadas | — | — | Sim |
| Modelos de IA liberados | Econômicos (peso até 2×) | Até peso 9× (Sonnet, Gemini Flash) | Todos, incluindo premium |
| Requisições de IA por minuto | 20 | 60 | 200 |
| Suporte | E-mail | E-mail + chat | Prioritário |

Regra: **plano maior inclui tudo do menor**. Os recursos já existentes (`support`, `scheduling`, `automations`, `knowledge`, `bi`, `sites`, `multi_agent`, `custom_integrations`) continuam os mesmos; só entram limites numéricos novos.

### 2.3 Franquia de tokens por mês

| | Starter | Professional | Enterprise |
|---|---|---|---|
| Tokens WTX incluídos | **1.000.000** | **6.000.000** | **30.000.000** |
| Validade | Fim do ciclo (não acumula) | Fim do ciclo | Fim do ciclo |
| Custo máximo para a WTX* | R$ 2,85 | R$ 17,10 | R$ 85,50 |
| Custo máximo ÷ preço mensal | 1,9% | 3,8% | 5,7% |

\* Pior caso: o cliente gasta a franquia inteira. Como o peso de cada modelo cobre o custo real (seção 2.4), o custo máximo é o mesmo qualquer que seja o modelo escolhido: franquia × US$ 0,50 por milhão × R$ 5,70. Não inclui taxa do gateway de pagamento, impostos, servidor e banco.

**Ponto de atenção:** os limites atuais no banco são 200 mil / 2 milhões / 20 milhões. A proposta sobe a franquia, mas agora ela é *ponderada* por modelo. Com modelo peso 1×, o Starter faz ~660 respostas curtas por mês; com peso 8×, cerca de 80.

### 2.4 Tabela de gasto por modelo

**Unidade:** 1 token WTX = custo de 1 token do modelo de referência, que custa **US$ 0,50 por milhão de tokens** (mistura de 70% entrada e 30% saída). Cada chamada debita `(tokens de entrada + tokens de saída) × peso do modelo`. Pesos são sempre **arredondados para cima**, então a margem nunca fica negativa.

| Modelo | Entrada / saída (US$ por 1M) | Custo misto (US$/1M) | Peso WTX |
|---|---|---|---|
| Llama 3.1 8B (Groq)† | 0,05 / 0,08 | 0,059 | **0,25×** |
| Claude Haiku 5.5 | 0,10 / 0,50 | 0,220 | **0,5×** |
| GPT-5.4 nano | 0,20 / 1,25 | 0,515 | **1×** |
| Mistral Small† | 0,20 / 0,60 | 0,320 | **1×** |
| Llama 3.3 70B (Groq)† | 0,59 / 0,79 | 0,650 | **1,5×** |
| GPT-4.1 mini† | 0,40 / 1,60 | 0,760 | **2×** |
| Gemini 2.5 Flash-Lite§ | 0,10 / 0,40 | 0,190 | **0,5×** |
| Gemini 3.1 Flash-Lite§ | 0,25 / 1,50 | 0,625 | **1,5×** |
| Gemini 3.5 Flash-Lite§ | 0,30 / 2,50 | 0,960 | **2×** |
| Gemini 3.8 Flash§ | 0,75 / 3,75 (dobra em 01/01/2027: 1,50 / 7,50) | 1,650 (3,300) | **7×** (já considera a alta de 2027) |
| GPT-5.4 mini | 0,75 / 4,50 | 1,875 | **4×** |
| Mistral Large† | 2,00 / 6,00 | 3,200 | **7×** |
| Claude Sonnet 5.5 | 2 / 10 | 4,400 | **9×** |
| Claude Opus 5.5 | 4 / 20 | 8,800 | **18×** |
| GPT-6.3 Astra | 8 / 40 | 17,600 | **36×** |
| Claude Fable 5.2 | 8 / 40 | 17,600 | **36×** |

† Preços vindos da tabela `KNOWN_PRICES` do próprio sistema (`apps/ai/pricing.py`) ou de fonte secundária; **reconferir no site do provedor**. Os modelos GPT vêm da página de preços da OpenAI, os Claude da [documentação da Anthropic](https://platform.claude.com/docs/en/about-claude/pricing.md).
§ Preços do Gemini vindos de [blog de terceiros](https://www.morphllm.com/gemini-api-pricing) (dez/2026). **Não consegui abrir a página oficial do Google**: confirme antes de fechar os pesos. O `gemini-2.5-flash` (padrão atual do sistema) está obsoleto e, segundo esse blog, desde 01/12/2026 é redirecionado para o `gemini-3.5-flash-lite`. **Recomendação:** trocar o padrão para `gemini-3.5-flash-lite` (peso 2×) ou, mais barato, `gemini-3.1-flash-lite` (1,5×).

**Exemplos de consumo** (uma resposta de ~1.500 tokens reais):

| Modelo | Tokens WTX por resposta | Respostas na franquia Starter (1 M) | Professional (6 M) |
|---|---|---|---|
| Haiku 5.5 (0,5×) | 750 | ~1.330 | ~8.000 |
| GPT-5.4 nano (1×) | 1.500 | ~660 | ~4.000 |
| Gemini 3.5 Flash-Lite (2×) | 3.000 | ~330 | ~2.000 |
| Sonnet 5.5 (9×) | 13.500 | ~74 | ~440 |

Na tela do cliente, mostrar **"respostas estimadas restantes"** além do saldo em tokens, porque "tokens" não significa nada para dono de loja.

**Fase 1 (hoje):** todos os pagantes usam a conta Gemini da WTX. Recomendo liberar só **um modelo Gemini econômico** (`gemini-3.5-flash-lite`, peso 2×) para todos e deixar os premium para Professional/Enterprise, como na tabela de recursos.

### 2.5 Regras de estouro

| Situação | O que acontece |
|---|---|
| 80% da franquia | Aviso no app (banner) e e-mail ao administrador da empresa |
| 100% da franquia | Novas chamadas de IA são **bloqueadas** com mensagem clara e atalhos: comprar pacote ou fazer upgrade. Nada de cobrança automática surpresa |
| Excedente automático | **Desligado por padrão.** Se o administrador ligar, fica limitado a 200% da franquia e cobra o preço do pacote de 1 M |
| Ordem de consumo | 1º tokens do plano (vencem antes) → 2º tokens de pacotes → 3º bônus |
| Chamada em andamento no limite | Termina e pode deixar o saldo levemente negativo (até 1 resposta); o próximo pedido é bloqueado |
| Falha do provedor | Estorno automático dos tokens debitados |

### 2.6 Pacotes extras

| Pacote | Tokens WTX | Preço | Preço por 1 M | Custo máx. WTX | Margem bruta |
|---|---|---|---|---|---|
| Pequeno | 1.000.000 | R$ 14,90 | R$ 14,90 | R$ 2,85 | 81% |
| Médio | 5.000.000 | R$ 59,00 | R$ 11,80 | R$ 14,25 | 76% |
| Grande | 20.000.000 | R$ 199,00 | R$ 9,95 | R$ 57,00 | 71% |

Validade do pacote: **90 dias**, indicada no extrato. Só assinantes com plano ativo compram (mantém a regra "IA da WTX só para pagantes").

### 2.7 Incentivos éticos (sem empurrar gasto)

- Boas-vindas: 100 mil / 300 mil / 500 mil tokens no trial (seção 2.1).
- **Bônus de 10%** em pacote grande se o saldo estiver abaixo de 20%, uma vez por ciclo.
- Desconto de volume já embutido nos três pacotes.
- **Validade sempre visível** (franquia do plano: fim do ciclo; pacote: 90 dias) e extrato completo, sem taxas escondidas.
- Alerta de **gasto anormal** (3× a média diária) para o administrador, para evitar susto por agente em loop.
- Sem contagem regressiva falsa, sem "últimas unidades", sem upgrade forçado ao atingir o limite.

### 2.8 Como isso ficaria configurável no banco

Nada fixo no código; tudo editável no painel super admin:

- `Plan`: preço mensal e anual, limites (usuários, agentes, contatos, RAG, integrações), franquia de tokens, rate limit, lista de recursos e de modelos liberados.
- `ModelWeight`: provedor + modelo → peso (e data/fonte do preço).
- `TokenPackage`: nome, tokens, preço, validade em dias.
- Regras de estouro (limiar de aviso, excedente ligado/desligado, teto de excedente) por plano.

---

## 3. Riscos e perguntas para você decidir

1. **Preços** (R$ 149 / 449 / 1.499 e 20% anual): estão no lugar certo para o seu público?
2. **Franquia** de 1 M / 6 M / 30 M tokens WTX: mais generosa que a atual; ok?
3. **Excedente desligado por padrão** (só bloqueio + pacote): concorda?
4. **Gemini**: o padrão atual (`gemini-2.5-flash`) está obsoleto. Definir `WTX_AI_MODEL_GEMINI=gemini-3.5-flash-lite` no Render e confirmar o preço oficial.
5. **Gateway**: a taxa do Mercado Pago não entrou nas contas de margem.
6. **Impostos e nota fiscal** (emissão para clientes) não foram tratados aqui.
7. A cobrança do cartão já é pelo Mercado Pago; **plano anual** exige um segundo "preapproval" de 12 meses ou cobrança única, a definir.
8. Sem agendador em produção, a renovação mensal da carteira será feita na primeira chamada do ciclo.

**Próximo passo, depois da sua aprovação:** Etapa 3 (backend de planos, carteira, extrato e pesos), em um PR separado e com testes.
