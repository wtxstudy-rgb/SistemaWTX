# WTX Intelligence — Beyond Technology

Plataforma SaaS multi-tenant com CRM, atendimento, agendamentos, automações e IA multiagente.

**Status:** Fases 1–3 concluídas. Fase 4: base de conhecimento (busca textual), caixa de atendimento WhatsApp com envio e status, automações com gatilhos automáticos, BI agregado e **assistente de IA do site** implementados e testados com respostas simuladas das APIs externas. Fases 5–6: faltam decisões e credenciais externas (gateway de pagamento, embeddings, validação em staging); veja “O que ainda depende de você”.

## Como rodar

```bash
cp .env.example .env        # ajuste os valores; gere a CREDENTIALS_ENCRYPTION_KEY (comando no arquivo)
docker compose up --build
```

- Frontend: http://localhost:5173
- API: http://localhost:8000/api/ (health: `/api/core/health/`)
- Admin Django: http://localhost:8000/admin/

Criar o superadministrador da WTX:

```bash
docker compose exec backend python manage.py createsuperuser
```

Planos padrão (Starter, Professional, Enterprise) são criados no primeiro cadastro de empresa e editados pelo superadministrador.

Toda empresa nova começa em 14 dias de teste no **Starter**, que **não inclui Agendamentos** (é recurso do Professional). Até existir o gateway de pagamento (Fase 5), troque o plano de uma empresa pelo terminal:

```bash
docker compose exec backend python manage.py set_plan <slug-da-empresa> professional
```

O `slug` aparece no admin Django (`/admin/`, em Companies).

### Sem Docker

```bash
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
DJANGO_DEBUG=1 python manage.py migrate && DJANGO_DEBUG=1 python manage.py runserver   # SQLite local

cd frontend && npm install && npm run dev
```

### Testes

```bash
cd backend && DJANGO_DEBUG=1 python -m pytest
cd frontend && npm run typecheck && npm run build
```

## Arquitetura (Fases 1 a 3)

```
backend/
  config/            settings, urls, celery
  apps/core/         TenantModel (base multi-tenant), AuditLog, permissões por função e por recurso do plano, criptografia Fernet
  apps/accounts/     Company, User (login por e-mail), JWT, cadastro de empresa, gestão de usuários (respeita o limite do plano)
  apps/billing/      Plan, Subscription (preços e limites configuráveis; gateway de pagamento fica para a Fase 5)
  apps/crm/          Contact (clientes e leads, etapa do funil), Interaction, FollowUpTask
  apps/scheduling/   Service, Professional, WorkingHours, Appointment + cálculo de disponibilidade
  apps/dashboard/    indicadores calculados do banco
frontend/            React + TS + Vite + Tailwind + Recharts; tema WTX; layout com os 12 itens de menu
```

### O que a Fase 2 entrega

- **Dashboard:** total de clientes, novos leads, vendas, receita, taxa de conversão, agendamentos, gráfico diário e funil, atividades recentes; período de 7, 30 ou 90 dias. Tudo vem do banco. Sem dados, mostra zero e "—", nunca números inventados. "Atendimentos" fica em "—" até a Fase 4.
- **Clientes:** lista com busca e filtro, cadastro e edição, histórico de interações (imutável) e tarefas de acompanhamento com prazo.
- **CRM Kanban:** 6 colunas (Novo contato, Primeiro atendimento, Em negociação, Proposta enviada, Venda concluída, Perdido). Arrastar move o contato no servidor; há também um seletor em cada cartão (celular e teclado). Perdido pede motivo opcional.
- **Agendamentos:** agenda por dia e profissional; reserva guiada pelos horários realmente livres; confirmar, cancelar (com motivo), concluir e marcar falta. Gerentes configuram serviços, profissionais e jornadas (vários blocos por dia permitem intervalo de almoço).

### Regras de negócio que valem saber

- **Venda e receita** só contam quando o contato é movido para "Venda concluída" no funil (usa o valor do negócio). Cliente cadastrado direto como "Cliente" nasce na coluna final, mas **não** conta como venda nem receita.
- **Taxa de conversão** = leads criados no período que já viraram venda ÷ leads criados no período.
- **Agenda:** sem conflito de horário por profissional (a reserva trava o profissional para impedir duas reservas simultâneas), respeitando jornada e duração do serviço; não cruza a meia-noite; não agenda no passado; concluir ou marcar falta só depois do início. Cancelar libera o horário. Serviço ou profissional com histórico não é excluído, apenas desativado.
- **Permissões:** visualizador só lê; funcionário cria e edita contatos, interações, tarefas e agendamentos; **gerente** exclui contatos e configura a agenda; administrador gerencia usuários. Usuário de outra empresa nunca aparece em campos como "responsável" (id de outra empresa é tratado como inexistente).
- **Plano:** Dashboard, CRM e Clientes exigem os recursos `dashboard` e `customers` (todos os planos); Agendamentos exige `scheduling` (Professional e Enterprise). O limite de usuários do plano é aplicado ao criar e ao reativar usuários.

### Multi-tenancy

- Todo modelo de negócio herda de `TenantModel` (campo `company`) e todo viewset usa `TenantScopedMixin`: a listagem é filtrada pela empresa do usuário e a empresa **nunca** vem do cliente na criação.
- Acessar objeto de outra empresa devolve **404**, sem confirmar que ele existe.
- Empresa suspensa perde o acesso imediatamente, mesmo com token válido.
- O superadministrador WTX não pertence a nenhuma empresa e não acessa dados de tenants pelas rotas de empresa.

### Papéis

`admin` (empresa) > `manager` > `staff` > `viewer` (somente leitura). Superadministrador WTX é um perfil separado (`is_platform_admin`).

### Segurança já implementada

JWT com access de 15 min e refresh rotativo com blacklist; refresh token mantido apenas em memória (não persiste em `localStorage`, portanto a sessão termina ao recarregar a página); senhas com Argon2id como hasher preferencial e PBKDF2 mantido para migração automática dos hashes existentes após login; validadores de senha (mín. 10 caracteres); rate limit para login/cadastro e recuperação; auditoria de logins bem-sucedidos e malsucedidos; recuperação de senha com token de uso único/expiração e revogação dos refresh tokens existentes; CSP, Permissions-Policy e cabeçalhos de segurança no Nginx; criptografia Fernet para credenciais de IA; nenhuma chave privada no frontend; usuários nunca são apagados, apenas desativados.

**Produção:** `production.py` exige SMTP e `PASSWORD_RESET_FRONTEND_URL` HTTPS para habilitar recuperação de senha. Configure `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` (ou `EMAIL_USE_SSL`, nunca ambos), `DEFAULT_FROM_EMAIL` e `PASSWORD_RESET_FRONTEND_URL` no ambiente do backend. Não coloque credenciais reais no `.env.example` ou no Git.

**Sessão:** por segurança, o refresh token fica somente em memória; o usuário precisará entrar novamente se atualizar/reabrir a página.

### Endpoints

| Método | Rota | Acesso |
|---|---|---|
| POST | `/api/auth/register/` | público (cria empresa + admin + teste de 14 dias) |
| POST | `/api/auth/login/` · `/refresh/` · `/logout/` | público / autenticado |
| POST | `/api/auth/password-reset/` · `/password-reset/confirm/` | público, com rate limit e token de uso único |
| GET | `/api/auth/me/` | autenticado |
| CRUD | `/api/auth/users/` | admin da empresa (DELETE desativa) |
| GET | `/api/core/context/` · `/api/core/health/` | membro da empresa / público |
| GET | `/api/billing/subscription/` | membro da empresa |
| CRUD | `/api/billing/plans/` | leitura: membros; escrita: superadmin WTX |
| GET | `/api/dashboard/?days=30` | membro (1 a 365 dias) |
| CRUD | `/api/crm/contacts/` (`?search=&kind=&stage=&origin=&responsible=`) | leitura: membros; escrita: funcionário+; exclusão: gerente+ |
| POST | `/api/crm/contacts/{id}/move/` · GET `/api/crm/contacts/board/` | funcionário+ · membro |
| CRUD | `/api/crm/interactions/` (sem edição) · `/api/crm/tasks/` | funcionário+ |
| CRUD | `/api/scheduling/services/` · `/professionals/` · `/working-hours/` | leitura: membros; escrita: gerente+ |
| GET | `/api/scheduling/availability/?service=&date=AAAA-MM-DD` | membro |
| CRUD | `/api/scheduling/appointments/` (`?date=&from=&to=&professional=&status=`) | funcionário+ |
| POST | `/api/scheduling/appointments/{id}/status/` | funcionário+ (`confirmed`, `canceled`, `completed`, `no_show`) |
| POST | `/api/ai/chat/` | funcionário+ com IA no plano (modos colaborativo/profundo: Enterprise); 30/min |
| GET/PATCH/DELETE | `/api/ai/conversations/` · GET `/{id}/export/` | dono da conversa (privadas) |
| GET | `/api/ai/executions/{id}/` · POST `/{id}/cancel/` | dono (conteúdo) · admin (conteúdo e interromper) · gerente (só métricas) |
| GET/PATCH | `/api/ai/agents/{code}/` | leitura: funcionário+; escrita: admin |
| GET | `/api/ai/providers/` · PUT/DELETE `/{code}/` · POST `/{code}/test/` | leitura: gerente+; escrita e teste: admin (teste 6/min) |
| GET/PATCH | `/api/ai/settings/` | leitura: gerente+; escrita: admin |
| GET | `/api/ai/usage/?days=30` · `/api/ai/activity/` | gerente+ |

## Inteligência artificial (Fase 3)

**Como usar:** em *AI Control Center → Provedores*, o administrador cadastra a chave de API da própria conta em OpenAI, Anthropic, Google Gemini, Mistral ou Groq (a WTX não fornece chaves). A chave é criptografada (Fernet, exige `CREDENTIALS_ENCRYPTION_KEY`), nunca volta ao navegador (só os 4 últimos caracteres) e não entra em logs. Use **Testar** para validar chave e modelo. Depois, converse em **WTX AI Chat**.

**Modos do chat:** *Resposta rápida* (WTX Master), *Especialista* (um agente à escolha), *Colaborativo* e *Análise profunda* (plano Enterprise).

**Fluxo colaborativo:** o WTX Master planeja (JSON) quais especialistas são necessários → eles trabalham em ondas (em paralelo quando independentes; em sequência quando um depende do resultado do outro) → o WTX Reviewer revisa → o Master consolida. A análise profunda acrescenta um rascunho do Master e uma segunda revisão. Se o plano do Master vier ilegível, um roteamento por palavras-chave assume. O chat mostra quais agentes participaram, com modelo, tokens e custo estimado de cada chamada.

**Agentes:** WTX Master, Analyst, Developer, Strategist, Creative, Researcher, Security e Reviewer. Cada empresa liga/desliga agentes, define se colaboram e pode fixar provedor e modelo por agente. Os agentes **só aconselham**: nenhuma ação sobre clientes, vendas ou agenda é executada pela IA.

**Proteções de custo e loops:** máximo de chamadas por execução (`AI_MAX_CALLS_PER_EXECUTION`, 12) e de tokens por execução (`AI_MAX_TOKENS_PER_EXECUTION`, 60 000; a consolidação final é isenta para entregar o que foi feito), franquia mensal de tokens do plano, limite mensal de custo opcional por empresa, botão **Interromper**, e nenhum agente chama outro por conta própria. Se um provedor falhar, o próximo por prioridade assume (fallback).

**Privacidade:** as conversas são privadas ao usuário (nem o administrador as lê); gerentes veem apenas métricas. Dados do negócio só chegam à IA se o administrador ligar *Permitir que os agentes vejam indicadores* (desligado por padrão) e, mesmo assim, apenas números agregados, nunca nomes, e-mails, telefones ou anotações de clientes. Anexos aceitos: texto (`.txt`, `.md`, `.csv`, `.json`, `.log`).

**Limitações honestas:**
- Os conectores seguem a documentação oficial de cada API, mas **ainda não foram exercitados contra as APIs reais** (sem chaves neste ambiente de desenvolvimento): os testes automatizados usam respostas simuladas. Teste cada provedor com o botão *Testar* antes de depender dele.
- O custo exibido é **estimativa** a partir de preços aproximados no código ou de preços informados pelo administrador; não é a fatura do provedor. Sem preço conhecido, aparece “n/d”.
- O agente *Researcher* não tem acesso à internet: trabalha com o conhecimento do modelo e deixa isso explícito.
- O provedor **Simulado** (respostas fictícias, sempre rotuladas) só existe quando `AI_ALLOW_MOCK=1` (padrão em `DJANGO_DEBUG=1`) e nunca substitui um provedor real que falhou.

Variáveis: `AI_ALLOW_MOCK`, `AI_RUN_INLINE` (executa dentro da requisição, útil sem Redis/Celery em desenvolvimento; em produção deixe desligado e mantenha o worker Celery), `AI_REQUEST_TIMEOUT`, `AI_MAX_CALLS_PER_EXECUTION`, `AI_MAX_TOKENS_PER_EXECUTION`.

## Fases 4–6: módulos adicionados e limites atuais

### Fase 4 — avançados

> Atualização: o envio de WhatsApp, os gatilhos automáticos, a ação *Atribuir conversa*, a ação *Enviar template* e o assistente do site (seção abaixo) foram implementados. Os trechos “ainda não implementado” desta seção que tratam disso estão superados.

- **Conhecimento:** documentos textuais por empresa, indexação em chunks, busca lexical com trechos e citações. A busca semântica com embeddings do Gemini está implementada (veja a seção própria); vetores em JSON, sem pgvector.
- **BI:** indicadores agregados de conversas, mensagens e documentos, sempre isolados por tenant; não há consulta livre a SQL nem BI de linguagem natural.
- **Atendimento:** caixa de conversas e mensagens recebidas via webhook Meta/WhatsApp, com verificação HMAC, mapeamento explícito `phone_number_id` → empresa e deduplicação do ID da mensagem. Configuração opcional no backend: `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_TENANT_PHONE_IDS` (JSON). É necessária URL HTTPS pública registrada no app da Meta. Envio de mensagens, templates, status de entrega e token por tenant **ainda não estão implementados**.
- **Automações:** criação/listagem de regras e execução manual idempotente de ações permitidas. Hoje a única ação com efeito implementado é adicionar a etiqueta `acompanhamento` a uma conversa; gatilhos automáticos por evento/prazo e Celery Beat não estão habilitados.
- Acesso a atendimento/automações/conhecimento é aplicado no backend por papel e recurso do plano. BI entrega somente contagens agregadas.

### Fase 5 — comercialização

- A página **Plano e limites** mostra assinatura, estado, assentos e tokens do mês; o painel WTX lista e altera plano/status, protegido para `is_platform_admin`.
- Eventos de billing são deduplicados e processados por transições de estado auditadas. Webhook generic HMAC fica desligado até definir `BILLING_WEBHOOK_SECRET`; payload persistido é minimizado e a empresa é resolvida pelos IDs externos gravados na assinatura.
- **Mercado Pago foi escolhido e integrado** (veja a seção “Cobrança com Mercado Pago”). `checkout_enabled` só fica `true` com `MERCADOPAGO_ACCESS_TOKEN` configurado.
- Limites de assentos e franquia de tokens existentes são expostos/aplicados no backend; não há política de downgrade automático ou cobrança proporcional.

### Fase 6 — produção

- Há `backend/config/production.py` com validação fail-closed, `docker-compose.prod.yml`, imagens de produção, healthcheck, CI GitHub Actions e [guia operacional](docs/production.md).
- Compose/containers foram revisados estaticamente, mas **não foram buildados/executados com Docker neste ambiente**. Faça o rollout primeiro em staging; configure TLS no proxy/ingress externo e `.env.prod` fora do controle de versão.
- Antes do go-live: escolha/configure o gateway e WhatsApp, embeddings, provedores IA, armazenamento/backup e domínio; teste cada integração com credenciais de sandbox, faça backup seguido de restore e valide rollback/alertas. A perda de `CREDENTIALS_ENCRYPTION_KEY` impede decifrar credenciais de IA já persistidas.

## Assistente do site (chatbot público)

Chatbot que conversa com visitantes do site público (ex.: a página na Lovable), **comanda o site** e **gera leads no CRM**.

- **Endpoint:** `POST /api/assistant/chat/` (público, com limite por IP e teto diário). Desligado por padrão (`ASSISTANT_ENABLED=0`).
- **IA:** fila **Claude → ChatGPT → Gemini** com chaves da plataforma (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`). Quem falha (crédito esgotado, chave inválida, limite, queda) vai para o final da fila e descansa por um tempo (10 min para crédito/chave, 60 s para limite/queda, 120 s para outros erros). O estado da fila fica no cache do Django, compartilhado entre workers quando há Redis. Só entram provedores com chave.
- **Ações no navegador** (executadas pelo widget): rolar até seções, filtrar projetos, preencher o formulário de contato (nunca envia), botão de WhatsApp com mensagem pronta, botão de acesso à plataforma.
- **Ações no servidor:** `search_knowledge` (base de conhecimento da empresa dona do site, nunca de outro tenant) e `save_lead`, que cria o contato no CRM (origem *Site*, etapa *Novo contato*, com nota de histórico) **somente com consentimento explícito** do visitante; deduplica por e-mail/telefone e limita 5 leads por hora por IP.
- **Segurança:** CORS só para `ASSISTANT_ALLOWED_ORIGINS`; histórico vindo do navegador é saneado (só blocos e ferramentas conhecidos, tamanhos limitados); resultados de ferramentas são tratados como dados, não instruções; o widget insere texto, nunca HTML.
- **Instalação no site:** o painel (*Integrações*) mostra o código pronto e o estado real (provedores com chave, leads em 30 dias, origens). O widget é servido pela própria plataforma em `/wtx-chat.js`:
  ```html
  <script src="https://SEU-APP/wtx-chat.js" defer data-endpoint="https://SUA-API/api/assistant/chat/"></script>
  ```
- **Configuração mínima:** crie a empresa da WTX na plataforma, ponha o slug dela em `ASSISTANT_TENANT_SLUG`, adicione o domínio do site em `ASSISTANT_ALLOWED_ORIGINS`, defina ao menos uma chave de IA e `ASSISTANT_ENABLED=1`. Cadastre FAQs e serviços em *Base de conhecimento* e indexe.
- **Observação:** o chatbot só enxerga a empresa dona do site. Ele não tem acesso a dados de clientes de outras empresas.

## Cobrança com Mercado Pago (Fase 5)

Assinatura mensal recorrente pela API de assinaturas (preapproval) do Mercado Pago.

- **Contratar:** o administrador da empresa escolhe o plano em *Plano e limites* → `POST /api/billing/checkout/` cria a assinatura pendente e devolve o link de pagamento (hospedado no Mercado Pago; nenhum dado de cartão passa por aqui). O plano só muda depois da confirmação.
- **Webhook:** `POST /api/billing/mercadopago/webhook/` valida a assinatura `x-signature` (HMAC-SHA256 com `MERCADOPAGO_WEBHOOK_SECRET`, janela de 10 min) e **consulta a API do Mercado Pago** para saber o estado real; o conteúdo do aviso não é confiável. A empresa é identificada pelo ID da assinatura que nós gravamos, nunca pelo payload. Idempotente (reenvios são ignorados); se a consulta falhar devolve 502 para o Mercado Pago reenviar.
- **Estados:** autorizada → *Ativa* (período até a próxima cobrança + `BILLING_GRACE_DAYS`); pausada ou pagamento recusado → *Pagamento pendente*; cancelada → *Cancelada*. Quem cancelou pode assinar de novo (registrado na auditoria).
- **Proteção contra adulteração:** o plano só é aplicado se o valor autorizado no Mercado Pago for igual ao preço do plano; senão registra `amount_mismatch` e não ativa.
- **Cancelar:** `POST /api/billing/cancel/` (admin da empresa) cancela no Mercado Pago e sincroniza.
- **Configuração:** `MERCADOPAGO_ACCESS_TOKEN`, `MERCADOPAGO_WEBHOOK_SECRET`, `BILLING_NOTIFICATION_URL` (URL pública HTTPS do webhook) e `BILLING_BACK_URL`. No painel do Mercado Pago, cadastre o webhook com os eventos *Planos e assinaturas* e *Pagamentos*. Sem o token, nada de cobrança aparece como disponível.
- **Limitações:** só mensal em BRL, sem proporcional/downgrade automático, sem emissão de nota fiscal. O código segue a documentação do Mercado Pago, mas **não foi exercitado contra a API real**: teste primeiro com credenciais e usuários de teste.

## Busca semântica (Fase 4)

Embeddings do Gemini (`gemini-embedding-001`, 768 dimensões normalizadas) gravados em cada trecho; a consulta é vetorizada e comparada por cosseno, só dentro da empresa. É **híbrida**: trechos ainda sem vetor, ou de outro modelo, continuam achados pela busca textual, e se o Google falhar a busca cai para texto sem erro. A falha ao gerar vetores aparece no documento (“sem vetores”) em vez de falhar a indexação. Os vetores ficam em JSON e a comparação é feita em Python, adequado para milhares de trechos por empresa; para volumes bem maiores, migrar para pgvector. Desligada por padrão porque envia o texto dos documentos ao Google.

## O que ainda depende de você (não dá para concluir só com código)

| Item | Falta |
|---|---|
| Cobrança (Fase 5) | Conta do Mercado Pago com as credenciais de produção, **preço de cada plano definido no Django Admin** (hoje todos estão em R$ 0 e a contratação fica bloqueada), webhook cadastrado no painel e um teste com usuários de teste do Mercado Pago. |
| Busca semântica | Ligar `EMBEDDINGS_ENABLED=1` com chave Gemini e decidir se pode enviar o conteúdo dos documentos ao Google. Depois use *Reindexar todos*. |
| WhatsApp real | App na Meta, número verificado, templates aprovados, URL HTTPS pública. O código de envio segue a documentação oficial da Cloud API, mas **não foi exercitado contra a API real**. |
| Provedores de IA | Chaves reais. Os conectores e a fila do assistente foram testados com respostas simuladas; valide cada provedor com chave real e confira os nomes de modelo da sua conta. |
| Produção (Fase 6) | Build e subida do Docker em staging, TLS/domínio, backup + restore testado, alertas. |

## Roadmap

1. **Fundação** — concluída
2. **Plataforma empresarial** (dashboard, CRM Kanban, clientes, agendamentos) — concluída
3. IA: conectores de provedores, WTX AI Orchestrator, 8 agentes, chat, AI Control Center — **concluída**
4. Avançados — **atendimento (envio/status), automações com gatilhos, conhecimento com busca textual e semântica, BI e assistente do site implementados; busca semântica (Gemini) implementados; teste com WhatsApp real pendente**
5. Comercialização — **checkout e assinatura recorrente via Mercado Pago implementados e testados com respostas simuladas; falta credencial real e preço dos planos**
6. Produção — **arquivos de implantação/CI/hardening adicionados; build e smoke test de Docker/staging pendentes**
