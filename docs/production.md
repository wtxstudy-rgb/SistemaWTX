# Operação em produção

Esta configuração é adicional e isolada: usa `backend.config.production`, `docker-compose.prod.yml` e Dockerfiles próprios. Não execute o compose de desenvolvimento em produção. A publicação exige Docker Engine com Compose v2 e um proxy TLS externo (ou balanceador) que encaminhe `X-Forwarded-Proto: https`; somente a porta web local é publicada pelo compose. PostgreSQL e Redis permanecem na rede privada.

## Requisitos e configuração inicial

Use uma máquina administrada, com armazenamento persistente e monitorado para Docker volumes, proxy TLS, firewall e acesso SSH limitado. Instale Docker Engine/Compose v2. Gere segredos fortes aleatórios e mantenha `.env.prod` fora do repositório, com permissão `0600`; nunca grave segredos em logs, imagens, CI, tickets ou shell history. Exemplo de segredos:

```sh
umask 077
python3 - <<'PY'
import secrets
from cryptography.fernet import Fernet
print('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(64))
print('POSTGRES_PASSWORD=' + secrets.token_urlsafe(36))
print('REDIS_PASSWORD=' + secrets.token_urlsafe(36))
print('CREDENTIALS_ENCRYPTION_KEY=' + Fernet.generate_key().decode())
PY
```

Crie `.env.prod` (não versionar) com os valores gerados e os campos abaixo. As senhas de banco/Redis devem ser URL-safe, pois o compose as interpola em URLs. Use os domínios reais e HTTPS para origens. `DATABASE_URL` é gerado internamente para o serviço; banco externo exige alterar o compose e configurar TLS conforme política da organização.

```dotenv
DJANGO_SECRET_KEY=<segredo-aleatório-com-mais-de-50-caracteres>
DJANGO_ALLOWED_HOSTS=app.exemplo.com
CORS_ALLOWED_ORIGINS=https://app.exemplo.com
CSRF_TRUSTED_ORIGINS=https://app.exemplo.com
POSTGRES_DB=wtx
POSTGRES_USER=wtx
POSTGRES_PASSWORD=<senha-url-safe>
REDIS_PASSWORD=<senha-url-safe>
CREDENTIALS_ENCRYPTION_KEY=<chave-fernet-base64>
HTTP_BIND=127.0.0.1
HTTP_PORT=8080
# Opcional: tags imutáveis publicadas em registry, preferível ao build local.
BACKEND_IMAGE=registry.exemplo.com/wtx/backend:<git-sha>
FRONTEND_IMAGE=registry.exemplo.com/wtx/frontend:<git-sha>
```

Além dessas variáveis, o backend herdará configurações funcionais existentes, tais como credenciais do provedor de IA (por exemplo, OpenAI ou Anthropic, conforme habilitado pelas funcionalidades em uso), `JWT_ACCESS_MINUTES`, `JWT_REFRESH_DAYS`, `AI_REQUEST_TIMEOUT`, `AI_MAX_CALLS_PER_EXECUTION` e `AI_MAX_TOKENS_PER_EXECUTION`. Adicione-as ao `.env.prod` somente se os respectivos caminhos forem usados. O `production.py` falha se faltarem a chave Django, hosts, origem CORS, URL PostgreSQL ou chave Fernet; proíbe `DEBUG`, mocks e execução inline de tarefas. Configure com Compose o Redis protegido e o serviço de worker Celery.

A chave Fernet precisa ser preservada com backup seguro: perder/trocar a chave impede descriptografar credenciais já armazenadas. Rotacioná-la requer plano de recriptografia coordenado com a aplicação; não basta substituir o segredo.

## Implantação e atualização

Faça checkout de uma revisão aprovada. Para build local, configure tags imutáveis em `.env.prod`, depois execute:

```sh
docker compose --env-file .env.prod -f docker-compose.prod.yml config
docker compose --env-file .env.prod -f docker-compose.prod.yml build --pull
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d db redis
# Migrações em uma execução explícita; revise o impacto antes de migrar grandes bases.
docker compose --env-file .env.prod -f docker-compose.prod.yml run --rm backend python manage.py migrate --noinput
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d backend worker frontend
docker compose --env-file .env.prod -f docker-compose.prod.yml ps
docker compose --env-file .env.prod -f docker-compose.prod.yml logs --tail=100 backend worker frontend
```

Em deploys sem interrupção, publicar as imagens com digest ou tag de commit e ajustar o rollout do orquestrador; o compose simples recria serviços e não fornece rolling deploy. O CI roda pytest, `manage.py check`, detecção de migrações pendentes, `npm ci`, typecheck e build. O pipeline não publica imagens nem executa migrações automaticamente.

Configure o proxy externo para encaminhar o tráfego HTTPS para `127.0.0.1:8080`, preservar `Host`, e definir o cabeçalho `X-Forwarded-Proto: https`. O Django impõe redirect HTTPS, HSTS de um ano, cookies seguros, `nosniff`, `DENY` e política de referenciador estrita. Não habilite preload/HSTS em subdomínios até confirmar todos os subdomínios HTTPS. O proxy deve limitar tamanho de requisição, configurar timeouts apropriados e realizar renovação de certificados.

## Saúde e prontidão

Frontend `GET /healthz` confirma somente que Nginx serve HTTP; não indica dependências da API. O healthcheck do backend executa Django setup e consulta `SELECT 1` ao PostgreSQL. O worker não tem healthcheck Celery ativo neste compose: monitore fila/worker por observabilidade externa. A prontidão não valida provedores externos de IA nem Redis para requisições web.

## Backup e restauração

Faça backup consistente antes de cada migração/atualização e agende backups regulares criptografados, fora do host, com retenção e testes periódicos de restauração. Para uma cópia lógica do PostgreSQL:

```sh
umask 077
docker compose --env-file .env.prod -f docker-compose.prod.yml exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > wtx-$(date -u +%Y%m%dT%H%M%SZ).dump
```

O dump contém dados sensíveis; cifre-o e transfira-o para storage de backup restrito, não versionado. Faça também backup separado e cifrado do `.env.prod`/segredos no cofre aprovado. Redis contém fila/cache e pode conter resultados temporários; este compose ativa AOF em volume, mas não substitui backup consistente e testado quando os dados da fila forem críticos.

Para restore, pare escritas/serviços de aplicação, restaure em banco compatível (preferencialmente ambiente isolado de ensaio) usando `pg_restore --clean --if-exists -U <usuário> -d <banco> <dump>`, valide migrações e amostras de dados, recoloque a chave Fernet original, então inicie os serviços e teste a aplicação. Evite substituir volume PostgreSQL em execução. Registre RPO/RTO e teste restauração completa, inclusive segredos e imagens, periodicamente.

## Rollback e resposta a incidentes

Preserve a imagem anterior por digest/tag de commit. Para rollback de aplicação, reverta as referências `BACKEND_IMAGE`/`FRONTEND_IMAGE` à versão anterior e recrie serviços. Rollback de banco não é automático: migrações podem ser incompatíveis ou destrutivas; use migrações backward-compatible e restauração do backup pré-migração quando necessário, entendendo que isso pode perder gravações posteriores. Confirme compatibilidade entre frontend, backend e schema antes de reverter.

Em vazamento, revogue e rotacione os segredos afetados, invalide tokens/sessões conforme o plano de resposta, examine logs e restaure credenciais cifradas com a chave adequada. Mantenha controle de acesso mínimo, atualizações de imagens/base, varredura de vulnerabilidades e monitoramento de disco/DB/filas.

## Limitações conhecidas

A implantação é um blueprint Docker Compose de host único, sem alta disponibilidade, autoescalonamento, TLS embutido, gestão de segredos nativa, política de firewall, backup automático, monitoramento, logs centralizados nem publicação CI. O frontend encaminha `/api/` e `/admin/`; outros caminhos Django não estão expostos pelo Nginx. O backend readiness verifica banco, não integrações externas. Redis usa senha, mas não TLS na rede privada. Compose gera URLs de conexão com credenciais interpoladas; prefira senhas URL-safe. Imagens base devem ser atualizadas e fixadas/assinadas conforme controles da plataforma antes de produção regulada.


## Assistente do site: variáveis de produção

Defina no `.env.prod` (e repasse ao serviço `backend` no compose): `ASSISTANT_ENABLED=1`, `ASSISTANT_TENANT_SLUG`, `ASSISTANT_ALLOWED_ORIGINS` (https, sem `*`), ao menos uma de `ANTHROPIC_API_KEY`/`OPENAI_API_KEY`/`GEMINI_API_KEY`, e opcionalmente `WHATSAPP_ACCESS_TOKEN`. A fila de provedores e os limites de taxa usam o cache do Django; em produção ele aponta para o Redis do compose (`REDIS_URL`), então o descanso de um provedor vale para todos os workers. O IP do cliente é lido de `X-Forwarded-For` conforme `DRF_NUM_PROXIES` (1 = só o nginx do compose; 2 = proxy TLS/CDN na frente do nginx). Ajuste esse valor à sua topologia: valor menor que o real faz todos os visitantes dividirem o mesmo limite; valor maior deixa o limite burlável com cabeçalho forjado.
