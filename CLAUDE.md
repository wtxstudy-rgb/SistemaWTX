# Regras do projeto SistemaWTX

- Backend Django/DRF em `backend/`, frontend React/TS/Vite em `frontend/`. Multi-tenant: todo dado de cliente passa por `TenantModel` e `TenantScopedMixin`.
- Nunca commitar na `main`. Sempre branch + Pull Request pequeno. Nunca fazer merge.
- Nunca expor segredos, chaves ou senhas. Não alterar variáveis do Render nem o banco de produção. Migrações só via PR.
- Não apagar funcionalidades existentes nem mudar o contrato da API sem compatibilidade.
- Todo PR precisa de testes (`cd backend && pytest`) e `cd frontend && npx tsc --noEmit && npm run build` limpos.
- Mensagens ao usuário em português do Brasil.
- A fila de trabalho está em `docs/BACKLOG.md`.
