# Fila de trabalho do SistemaWTX

O piloto automático (`.github/workflows/autopilot.yml`) pega o **primeiro item não marcado** desta lista, implementa em uma branch própria e abre um Pull Request. Nunca faz merge: quem decide é o dono do projeto.

Regras que valem para todo item (também no `CLAUDE.md`): não apagar funcionalidades, não mexer em variáveis do Render nem no banco de produção, não expor segredos, não mudar contratos da API sem compatibilidade, escrever testes, entregar em PR pequeno e revisável.

Marque `[x]` quando o PR do item for mesclado. Itens que dependem só do dono ficam na seção "Só o dono".

## Código (o piloto automático pode fazer)

- [x] Limites do plano para agentes de IA (PR #33).
- [x] Integrações (variáveis de ambiente) e sites (1 por empresa) não têm o que limitar; ver PLANOS.md.
- [x] `/plano` (Meu plano) e `/planos` (escolher plano) são telas diferentes; nada a unificar.
- [x] Listas grandes: contatos, histórico de mensagens e agenda já eram paginados; as de atendimento, conhecimento e automações agora são limitadas (PR de paginação).
- [x] Bloqueio temporário da conta após senhas erradas (PR #37).
- [x] Verificação em duas etapas (TOTP) opcional (PR #38).
- [ ] Testes de ponta a ponta do fluxo cadastro → confirmar e-mail → trial → primeiro agente.

## Só o dono (Render, Neon, Google, Brevo)

- [ ] Trocar a senha do banco no Neon e atualizar `DATABASE_URL`.
- [ ] `GOOGLE_CLIENT_ID`, `PUBLIC_API_URL` e (opcional) `SENTRY_DSN` no Render.
- [ ] Chave Brevo v3 e remetente verificado; chaves de SMS se for usar.
- [ ] Remover `DJANGO_SUPERUSER_PASSWORD` do Render depois do primeiro login.
