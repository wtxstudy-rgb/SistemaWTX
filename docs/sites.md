# Meu site: sites dos clientes dentro do CRM

Cada empresa (planos Profissional e Enterprise; perfis gerente e administrador) monta e publica um site em **Meu site**.
O site fica em `https://<empresa>.<SITES_BASE_DOMAIN>` e é servido pelo próprio Django.

## Como funciona

- O conteúdo é **dado estruturado validado** (seções, textos, limites), nunca HTML. O servidor monta a página com template e escapa tudo.
- Há dois pontos de partida: **Gerar com IA** (usa a franquia de IA do plano; se falhar, cai no modelo pronto) e **Usar modelo pronto**.
- Existe **rascunho** e **versão publicada**. Editar não muda o site no ar até clicar em Publicar.
- O formulário de contato cria um contato no CRM com origem "Site" (ou registra uma nota se o e-mail/telefone já existir).
  Proteções: campo isca, 5 envios por hora por IP, 100 por dia por site, checagem de `Origin`.
- Páginas públicas têm CSP restrita (sem scripts), `X-Frame-Options: DENY` e `nosniff`.
- Se a empresa for suspensa ou o plano perder o recurso `sites`, o site sai do ar (404).

## Configuração em produção

1. **DNS curinga**: `*.sites.seudominio.com.br` apontando para o servidor/proxy.
2. **Certificado TLS curinga** (`*.sites.seudominio.com.br`) no proxy de fora. Let's Encrypt exige desafio DNS para curinga.
   O proxy deve encaminhar o cabeçalho `Host` original e `X-Forwarded-Proto: https`.
3. No `.env.prod`: `SITES_BASE_DOMAIN=sites.seudominio.com.br` (o Django aceita `.sites.seudominio.com.br` em `ALLOWED_HOSTS` sozinho).
4. Ao construir a imagem do frontend, passe o mesmo domínio: `SITES_BASE_DOMAIN=sites.seudominio.com.br docker compose --env-file .env.prod -f docker-compose.prod.yml build frontend`.
   O nginx recebe um bloco que envia `*.sites.seudominio.com.br` ao backend.
5. `python manage.py migrate` (cria a tabela de sites e libera o recurso nos planos Profissional e Enterprise existentes).

Sem `SITES_BASE_DOMAIN`, o editor funciona, mas **Publicar fica bloqueado**.

## Desenvolvimento

Com `DJANGO_DEBUG=1`, os sites abrem em `http://localhost:8000/s/<empresa>/` sem DNS. Para testar por subdomínio:
`curl -H "Host: empresa.sites.localhost" http://127.0.0.1:8000/` com `SITES_BASE_DOMAIN=sites.localhost`.

## Limites conhecidos

- DNS curinga, TLS curinga e o bloco do nginx **não foram testados de ponta a ponta** (exigem infraestrutura real); a lógica por `Host` foi testada no Django.
- Domínio próprio do cliente (`www.empresa.com.br`) não existe ainda. Exigirá verificação de DNS e emissão automática de certificado.
- Sem upload de imagens nesta versão (deliberado: evita arquivos de terceiros e superfície de ataque).
- O sitemap e a análise de acessos não estão incluídos.
