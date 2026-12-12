# WTX Intelligence — endurecimento de segurança

Esta revisão e as alterações foram feitas em uma cópia do pacote `SistemaWTX-redesign.zip`. O ZIP enviado originalmente não foi alterado.

## Alterações aplicadas

- Widget público: `data-title` agora é inserido por `textContent`/atributo DOM, nunca interpolado em HTML. `data-accent` aceita apenas hexadecimal `#RRGGBB`; qualquer outro valor volta ao azul padrão.
- Sessão frontend: refresh token removido de `localStorage` e mantido apenas em memória. Isso reduz persistência/exfiltração por XSS; em contrapartida, recarregar a página encerra a sessão e exige novo login.
- Senhas: Argon2id definido como primeiro hasher. Hashes PBKDF2 existentes continuam aceitos e são atualizados automaticamente pelo Django após autenticação bem-sucedida. Dependência `argon2-cffi` adicionada.
- Login: tentativas malsucedidas geram auditoria com e-mail mascarado e log de segurança; senha/token nunca são registrados.
- Recuperação: endpoints de solicitação e confirmação, resposta que não revela se o e-mail existe, limitação de 5 tentativas/hora, token Django de uso único/expiração enviado no fragmento da URL (não vai no request HTTP/Referer), validação de senha e blacklist de sessões renováveis anteriores. A tela `/recuperar-senha` foi adicionada.
- Nginx: CSP, Permissions-Policy, proteção de arquivos/pastas ocultos e cabeçalhos de segurança. O IP do cliente é lido de `X-Forwarded-For` conforme `DRF_NUM_PROXIES` (o nginx acrescenta o IP do peer e o Django só confia nos últimos N saltos), evitando aceitar IP forjado enviado pelo cliente.
- Documentação e `.env.example` atualizados.

## Variáveis obrigatórias para recuperação em produção

Configure no ambiente seguro do backend (não no repositório):

- `EMAIL_HOST`
- `EMAIL_PORT` (padrão 587)
- `EMAIL_HOST_USER`
- `EMAIL_HOST_PASSWORD`
- `EMAIL_USE_TLS=1` ou `EMAIL_USE_SSL=1` (não ambos)
- `DEFAULT_FROM_EMAIL`
- `PASSWORD_RESET_FRONTEND_URL=https://SEU-DOMINIO/recuperar-senha`

O backend de produção falha ao iniciar se SMTP ou a URL HTTPS não estiverem configurados. Isso evita publicar uma recuperação de senha aparentemente ativa que não consegue enviar e-mail.

## Verificações feitas nesta cópia

- `python -m compileall -q backend`: passou (sintaxe Python).
- `node --check frontend/public/wtx-chat.js`: passou.
- `nginx -t`: passou após substituir apenas o hostname `backend` por `127.0.0.1` na cópia temporária de teste; valida sintaxe do Nginx, não a resolução do serviço Docker.
- `npm ci`: falhou por erro do npm/ambiente de rede; o `node_modules` ficou incompleto. `tsc` não pôde encontrar `vite/client`; build React não validado.
- `pip install -r backend/requirements.txt`: falhou por DNS/rede indisponível; Django e DRF não estão instalados neste ambiente, então testes pytest/Django não puderam ser executados.
- Nenhum servidor foi iniciado e nenhum teste de invasão dinâmico foi executado.

## Pendências antes de produção

1. Instalar dependências em ambiente com acesso aos registries e executar `python -m pytest`, `npm run typecheck` e `npm run build`.
2. Configurar SMTP e testar entrega real de recuperação em staging.
3. Testar CSP no domínio real e ajustar `connect-src` para os serviços HTTPS realmente utilizados, sem abrir origens desnecessárias.
4. Executar testes dinâmicos locais de IDOR/tenant, permissões, login, rate limit, CSRF, webhooks e exposição HTTP de arquivos.
5. Fornecer clone Git completo para varredura do histórico. O ZIP não contém `.git`.
6. Confirmar proxy/TLS e variáveis do ambiente hospedado. Nenhuma chave foi revogada ou alterada.

**Importante:** essas correções reduzem riscos identificados no código, mas não certificam o sistema nem garantem ausência de vulnerabilidades. Não houve publicação nem alteração no sistema em produção.

## Conectar com OpenRouter (login em vez de chave)

- Fluxo OAuth com PKCE (S256): o verificador e o `state` ficam no servidor (cache, 10 minutos, uso único, preso à empresa e ao usuário). O navegador só recebe o `code`.
- O endereço de retorno é validado contra `CORS_ALLOWED_ORIGINS` e precisa terminar em `/conectar-ia`.
- Como o login do sistema fica só em memória, o OpenRouter abre numa janela separada; a página `/conectar-ia` apenas repassa o código à janela principal, sem enviar nada ao servidor.
- A chave recebida é criptografada (Fernet) e nunca volta para o navegador. Só administradores conectam ou desconectam.
