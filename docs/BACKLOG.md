# Fila de trabalho do SistemaWTX

O piloto automático (`.github/workflows/autopilot.yml`) pega o **primeiro item não marcado** desta lista, implementa em uma branch própria e abre um Pull Request. Nunca faz merge: quem decide é o dono do projeto.

Regras que valem para todo item (também no `CLAUDE.md`): não apagar funcionalidades, não mexer em variáveis do Render nem no banco de produção, não expor segredos, não mudar contratos da API sem compatibilidade, escrever testes, entregar em PR pequeno e revisável.

Marque `[x]` quando o PR do item for mesclado. Itens que dependem só do dono ficam na seção "Só o dono".

## Código (o piloto automático pode fazer)

- [ ] Impor limites do plano para agentes de IA (criar acima do limite devolve 403 com mensagem clara, e a tela mostra o uso).
- [ ] Impor limites do plano para integrações e para sites.
- [ ] Unificar as rotas `/plano` e `/planos` em uma só, com redirecionamento da antiga.
- [ ] Paginação nas listas grandes do front (contatos, histórico de mensagens, agendamentos).
- [ ] Bloqueio temporário da conta após várias senhas erradas (com aviso por e-mail ao dono da conta).
- [ ] Autenticação em dois fatores (TOTP) opcional para administradores.
- [ ] Testes de ponta a ponta do fluxo cadastro → confirmar e-mail → trial → primeiro agente.

## Só o dono (Render, Neon, Google, Brevo)

- [ ] Trocar a senha do banco no Neon e atualizar `DATABASE_URL`.
- [ ] `GOOGLE_CLIENT_ID`, `PUBLIC_API_URL` e (opcional) `SENTRY_DSN` no Render.
- [ ] Chave Brevo v3 e remetente verificado; chaves de SMS se for usar.
- [ ] Remover `DJANGO_SUPERUSER_PASSWORD` do Render depois do primeiro login.
