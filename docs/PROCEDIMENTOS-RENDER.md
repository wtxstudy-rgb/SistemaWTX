# Procedimentos manuais no Render (auditoria P0)

Nada aqui é aplicado automaticamente. Faça na ordem. Nenhum valor de segredo deve ser colado em chat, issue ou commit.

## 1. Antes de fazer o merge: confira as variáveis do backend

Depois do merge, o servidor passa a usar `config.production` sozinho (quando `DJANGO_DEBUG` não está ligado). Se faltar algo,
o deploy **falha com a lista completa do que falta** e o Render mantém a versão anterior no ar.

| Variável | Regra |
|---|---|
| `DJANGO_SECRET_KEY` | 50+ caracteres aleatórios |
| `DJANGO_ALLOWED_HOSTS` | domínios do backend, separados por vírgula, sem `*`. O host `onrender.com` do próprio serviço é adicionado sozinho |
| `DATABASE_URL` | PostgreSQL (Neon) |
| `CREDENTIALS_ENCRYPTION_KEY` | chave Fernet válida (a mesma de hoje; trocar impede ler chaves de IA já salvas) |
| `CORS_ALLOWED_ORIGINS` | só `https://`, sem barra no final (ex.: `https://wtx-intelligence.onrender.com`) |
| `DJANGO_DEBUG` | **apague** a variável (o Render recusa DEBUG ligado) |
| `AI_RUN_INLINE` | **apague**. Em produção a IA agora usa a fila no PostgreSQL e ignora esta variável |

Como gerar uma `DJANGO_SECRET_KEY` nova (rode no seu computador): `python -c "import secrets; print(secrets.token_urlsafe(64))"`.
Trocar a chave desloga todo mundo uma vez; é esperado.

## 2. Migrations e deploy

O Start Command atual já roda `python manage.py migrate --noinput` antes do Gunicorn. Este PR traz duas migrations novas
(`ai.0004_execution_queue`: duas colunas e um índice; `core.0002_cache_table`: tabela `wtx_cache`). Elas não apagam dados.
Não mude o Start Command: o `gunicorn.conf.py` é lido sozinho (gthread, 4 threads, timeout 120 s).

Variáveis opcionais: `WEB_CONCURRENCY` (padrão 1, ideal para 512 MB), `GUNICORN_THREADS` (4), `GUNICORN_TIMEOUT` (120),
`AI_WORKER_THREADS` (2), `AI_STALE_SECONDS` (120).

## 3. Verificar depois do deploy

1. No log do Render: `Using worker: gthread` e nenhuma linha `RuntimeError: Configuração de produção incompleta`.
2. Entre, peça algo ao Assistente de IA: a resposta aparece em segundos (o status passa de `queued` para `completed`).
3. Recarregue a página (F5): você continua logado.
4. Opcional: `POST /api/auth/email-test/` como super admin confirma o envio de e-mail.

## 4. Cabeçalhos de segurança do site (static site do Render)

Static site → Settings → Headers. Adicione (Path `/*`):

| Header | Valor |
|---|---|
| `X-Frame-Options` | `DENY` |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=(), payment=(), usb=()` |
| `Content-Security-Policy` | `default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; font-src 'self' data:; connect-src 'self' https:` |

Esta política foi testada com o build real: 0 violações navegando em 12 telas (login, funil, clientes, agenda, IA, BI,
integrações, site, configurações, planos). Ela não afeta o `wtx-chat.js` nos sites dos clientes (CSP vale para o documento
que a envia, não para o script). Se algum dia o site carregar fontes ou scripts de outro domínio, inclua esse domínio.

Também confirme em Redirects/Rewrites: `/*` → `/index.html` (Rewrite).

## 5. Cookie de sessão (F5 sem deslogar)

Já funciona sem configurar nada: o navegador recebe um cookie `HttpOnly` e a sessão sobrevive ao recarregar.
Como front e API estão em subdomínios de `onrender.com` (sites diferentes), o cookie usa `SameSite=None; Secure`.
Navegadores que bloqueiam cookies de terceiros (Safari) continuam funcionando como antes, só sem a restauração no F5.

Quando você usar domínio próprio com os dois lados no mesmo domínio (ex.: `app.wtxdigital.com.br` e `api.wtxdigital.com.br`):
defina `REFRESH_COOKIE_SAMESITE=Lax` e, depois de testar, `REFRESH_COOKIE_ONLY=1` (o JavaScript deixa de receber o refresh token).

## 6. Limites por IP atrás do proxy

`DRF_NUM_PROXIES` (padrão 1) diz quantos proxies confiáveis existem na frente do app. Se o log de segurança mostrar o mesmo IP
para usuários diferentes, aumente para 2; se aceitar IP forjado, diminua. Confira com `POST /api/auth/login/` errado e veja o IP
registrado no log de auditoria.

## 7. Mensagens (e-mail e SMS para os clientes das empresas)

Tela "Mensagens" no menu. Modelos, campanhas, histórico e autorização dos contatos (LGPD). Roda no próprio servidor web, sem Cron Job.

| Variável | Para quê | Padrão |
|---|---|---|
| `PUBLIC_API_URL` | Endereço público da API, usado no link de "parar de receber" (ex.: `https://sistemawtx-python.onrender.com`). No Render, se vazio, usa `RENDER_EXTERNAL_URL`. | automático |
| `SMS_PROVIDER` | `twilio`, `brevo` ou `console` (`console` só em desenvolvimento: em produção o envio falha com aviso claro, nunca finge que enviou) | `console` |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM` | Twilio. `TWILIO_FROM` pode ser um número ou um Messaging Service (`MG…`) | vazio |
| `BREVO_SMS_SENDER` | Remetente do SMS pela Brevo (até 11 letras/números). Usa a mesma `BREVO_API_KEY` do e-mail | `WTX` |
| `EMAIL_PER_MINUTE`, `SMS_PER_MINUTE` | Ritmo de envio (protege a reputação do remetente) | 60 / 30 |
| `MESSAGING_EMAIL_DAILY_LIMIT`, `MESSAGING_SMS_DAILY_LIMIT` | Limite por empresa por dia. Um plano pode ter limite próprio nas chaves `messaging_email_daily` / `messaging_sms_daily` | 500 / 100 |
| `MESSAGING_MAX_ATTEMPTS` | Tentativas antes de marcar como falha (espera 2, 4, 8 min…) | 3 |
| `MESSAGING_BACKGROUND_WORKER` | `0` desliga o envio dentro do servidor web (para usar worker separado) | `1` |

- **E-mail** sai pelo mesmo backend HTTPS da Brevo da recuperação de senha. Precisa de `EMAIL_BACKEND`, `BREVO_API_KEY` e `DEFAULT_FROM_EMAIL` (remetente verificado na Brevo). Cada e-mail sai como "Nome da empresa via WTX".
- **SMS** exige conta no provedor e remetente/número aprovado (no Brasil, a operadora pode exigir cadastro do remetente).
- **Planos:** a migração libera `messaging` em Professional e Enterprise e `messaging_sms` em Enterprise. Só adiciona chaves e não sobrescreve o que o administrador mudou. Ajuste em Admin > Planos > `features`.
- **Worker separado (opcional, plano pago):** serviço com `python manage.py process_messages` e, no web, `MESSAGING_BACKGROUND_WORKER=0`. Para Cron Job: `python manage.py process_messages --once`.
- **Se o servidor reiniciar no meio de um envio**, a mensagem fica como "Falhou" com aviso. Ela não é reenviada sozinha, para não duplicar; o cliente confere e usa "Reenviar".
- **Teste antes de liberar:** crie um modelo de e-mail, registre autorização para um contato seu, envie uma campanha e confira o recebimento e o link de descadastro.

## 8. Ainda manuais (fora do código)

- Trocar a senha do banco no Neon e atualizar `DATABASE_URL`.
- Remover `DJANGO_SUPERUSER_PASSWORD` depois do primeiro login.
- Gerar a chave de API v3 da Brevo (`xkeysib-…`) e colocar só no Render.
- Worker dedicado (opcional, plano pago): serviço separado com `python manage.py run_ai_worker` e, no web, `AI_BACKGROUND_WORKER=0`.
- Redis (opcional): defina `REDIS_URL`; o cache e a fila do Celery passam a usá-lo (`AI_EXECUTION_BACKEND=celery`).

## 8. Confirmação de e-mail

Quem cria uma conta recebe por e-mail um link (vale 7 dias) para confirmar que o endereço é dele. Até confirmar, a pessoa entra
normalmente, mas **a IA (chat e geração de site com IA) e o convite de usuários ficam travados**; uma faixa no topo do painel
explica e tem o botão "Reenviar e-mail".

Antes do deploy:

1. O envio de e-mail precisa estar funcionando em produção (o mesmo da recuperação de senha). Teste com `POST /api/auth/email-test/`
   como super admin. Sem e-mail, ninguém novo consegue liberar a IA.
2. O link usa `PASSWORD_RESET_FRONTEND_URL` (só o endereço do site é aproveitado) ou, se ela não existir, a primeira origem HTTPS de
   `CORS_ALLOWED_ORIGINS`. O destino é `<site>/confirmar-email`.
3. A migration `accounts.0002_email_verified` marca **todas as contas que já existem como confirmadas**, para ninguém ser barrado.
   Só cadastros feitos depois do deploy precisam confirmar. Usuários convidados por um administrador já confirmado nascem confirmados;
   se o administrador trocar o e-mail de um usuário, o novo endereço precisa ser confirmado.
4. Limites: confirmar 20/hora por IP; reenviar 5/hora por usuário (`email_verify` e `email_resend` em `REST_FRAMEWORK`).

Para liberar manualmente uma conta (ex.: cliente que não recebe o e-mail), marque "Email verified" no usuário em `/admin/`.


## 11. Monitoramento de erros (opcional)

1. Crie uma conta em sentry.io (o plano grátis basta) e um projeto do tipo **Django**.
2. No Render, serviço do backend, adicione `SENTRY_DSN` com o DSN do projeto e faça o deploy.
3. Para testar, provoque um erro e veja se aparece no painel do Sentry. Sem `SENTRY_DSN` nada é enviado.

Só vão o erro, o trecho de código e a rota. Corpo das requisições, cookies, cabeçalhos, query string, IP e e-mail são removidos (`backend/config/monitoring.py`).
## 9. Login com Google

O botão "Entrar com Google" aparece na tela de login quando o backend tem a variável `GOOGLE_CLIENT_ID`. Sem ela, o botão fica
desativado ("Em breve") e nada mais muda. Não há segredo: o Client ID é público.

**Criar o Client ID (uma vez, ~10 min)**

1. Em https://console.cloud.google.com crie (ou escolha) um projeto.
2. **APIs e serviços → Tela de permissão OAuth**: tipo "Externo", nome do app "WTX Intelligence", e-mail de suporte e de contato.
   Escopos: os padrões (`email`, `profile`, `openid`) bastam, não precisa adicionar nenhum.
3. **Credenciais → Criar credenciais → ID do cliente OAuth → Aplicativo da Web.**
4. Em **Origens JavaScript autorizadas** coloque o endereço do site, exatamente como aparece no navegador
   (ex.: `https://app.seudominio.com`; para testar localmente, `http://localhost:5173`). **Não** precisa de "URI de redirecionamento".
5. Copie o ID (termina em `.apps.googleusercontent.com`).
6. No Render, no serviço do **backend**, crie `GOOGLE_CLIENT_ID` com esse valor e faça o deploy.
7. Na tela de permissão, clique em **Publicar app** (sai de "Teste"). Em "Teste", só e-mails cadastrados como testadores entram.

**Como funciona**

- Quem não tem conta: o Google cria a empresa (14 dias de teste) com o nome digitado em "Criar conta", ou o nome da pessoa no Google.
  O e-mail já nasce confirmado (o Google atesta que é da pessoa), então a IA e o convite de usuários já ficam liberados.
- Quem já tem conta com o mesmo e-mail **confirmado**: o Google é vinculado a ela e a senha antiga continua valendo.
- Conta com o mesmo e-mail ainda **não confirmada**: recusado de propósito (evita que alguém que cadastrou o e-mail de outra pessoa
  continue dentro da conta quando a dona entrar pelo Google). A pessoa confirma o e-mail pelo link ou usa "Esqueci minha senha".
- Super administradores da plataforma entram só com senha. Contas criadas pelo Google não têm senha até a pessoa usar "Esqueci minha senha".
- O site só aceita tokens emitidos para o **seu** Client ID (conferência de assinatura, destinatário, emissor e validade).
- O `nginx.prod.conf` já libera `accounts.google.com` na política de segurança (CSP). Se você usar outro proxy na frente, libere
  `script-src`/`style-src`/`frame-src` para `https://accounts.google.com/gsi/`.

Para desvincular uma conta (ex.: a pessoa trocou de conta Google), limpe o campo "Google sub" do usuário em `/admin/`.


## 10. Termos, Privacidade e direitos do titular (LGPD)

- **Dados da empresa nos textos:** preencha `frontend/src/legal.ts` (razão social, CNPJ, e-mail de contato/encarregado, foro). Campos vazios não aparecem nas páginas `/termos` e `/privacidade`.
- **Nova versão dos textos:** mude `versao` em `frontend/src/legal.ts` **e** `CURRENT_TERMS_VERSION` em `backend/apps/accounts/terms.py` (um teste confere que são iguais). Todos os usuários verão o pedido de novo aceite no próximo acesso.
- **Aceite:** o cadastro (e conta nova pelo Google) exige o aceite; ficam gravados `terms_version` e `terms_accepted_at` no usuário.
- **Direitos do titular:** em *Configurações > Privacidade e dados* a pessoa baixa os próprios dados, o administrador baixa os dados da empresa e qualquer um exclui a conta (`/api/auth/me/export/`, `/api/auth/company/export/`, `/api/auth/me/delete/`).
- **Exclusão:** a conta é anonimizada. Quem é a única pessoa da empresa apaga também os dados da empresa e cancela a assinatura no Mercado Pago antes. O extrato financeiro de tokens (imutável) e os registros de acesso são mantidos pelo prazo legal; confirme esse prazo com seu contador/advogado.
