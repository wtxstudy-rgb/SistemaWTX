import { Check, Copy, Plug, X } from "lucide-react";
import { useEffect, useState } from "react";
import { ApiError, api } from "../api";

type AssistantStatus = {
  enabled: boolean;
  is_owner_company: boolean;
  owner_configured: boolean;
  providers: string[];
  allowed_origins: string[];
  leads_30d: number;
};
type Channel = { whatsapp_send_enabled: boolean; webhook_signature_configured: boolean };

const PROVIDER_LABEL: Record<string, string> = { anthropic: "Claude (Anthropic)", openai: "ChatGPT (OpenAI)", gemini: "Gemini (Google)" };
const card = "rounded-xl border border-wtx-border bg-wtx-surface p-5";

function Badge({ ok, yes, no }: { ok: boolean; yes: string; no: string }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs ${ok ? "bg-emerald-500/10 text-emerald-300" : "bg-amber-500/10 text-amber-200"}`}>
      {ok ? <Check size={12} /> : <X size={12} />}
      {ok ? yes : no}
    </span>
  );
}

export default function Integrations() {
  const [status, setStatus] = useState<AssistantStatus | null>(null);
  const [channel, setChannel] = useState<Channel | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api<AssistantStatus>("/assistant/status/").then(setStatus).catch((e) => setError(e instanceof ApiError && e.status === 403 ? "" : "Não foi possível carregar o estado do assistente."));
    api<Channel>("/phase4/conversations/channel/").then(setChannel).catch(() => undefined);
  }, []);

  const apiBase = ((import.meta.env.VITE_API_URL as string | undefined) ?? `${window.location.origin}/api`).replace(/\/$/, "");
  const snippet = `<script src="${window.location.origin}/wtx-chat.js" defer\n  data-endpoint="${apiBase}/assistant/chat/"></script>`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(snippet);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* clipboard indisponível: o usuário pode selecionar o texto */
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="flex items-center gap-2 text-sm font-medium text-wtx-blue"><Plug size={14} /> INTEGRAÇÕES</p>
        <h1 className="mt-1 text-2xl font-semibold">Site, WhatsApp e assistente</h1>
        <p className="mt-1 text-sm text-wtx-muted">Estado real de cada integração. Nada aparece como ativo sem estar configurado no servidor.</p>
      </div>
      {error && <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">{error}</div>}

      <section className={`${card} space-y-4`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-semibold">Assistente do site (chatbot)</h2>
          {status && <Badge ok={status.enabled && status.providers.length > 0} yes="Ativo" no="Inativo" />}
        </div>
        {!status ? (
          <p className="text-sm text-wtx-muted">Disponível para administradores da empresa.</p>
        ) : (
          <>
            <p className="text-sm text-wtx-muted">
              Conversa com visitantes, comanda o site (rola até seções, filtra projetos, preenche o formulário) e registra leads no CRM quando o visitante autoriza.
            </p>
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div className="rounded-lg bg-wtx-raised p-3">
                <dt className="text-wtx-muted">Provedores de IA na fila</dt>
                <dd className="mt-1">{status.providers.length ? status.providers.map((p) => PROVIDER_LABEL[p] ?? p).join(" → ") : "Nenhum com chave configurada"}</dd>
              </div>
              <div className="rounded-lg bg-wtx-raised p-3">
                <dt className="text-wtx-muted">Leads recebidos (30 dias)</dt>
                <dd className="mt-1">{status.is_owner_company ? status.leads_30d : "—"}</dd>
              </div>
              <div className="rounded-lg bg-wtx-raised p-3 sm:col-span-2">
                <dt className="text-wtx-muted">Empresa que recebe os leads</dt>
                <dd className="mt-1">{status.owner_configured ? (status.is_owner_company ? "Esta empresa" : "Outra empresa (configurada no servidor)") : "Não configurada (ASSISTANT_TENANT_SLUG)"}</dd>
              </div>
              <div className="rounded-lg bg-wtx-raised p-3 sm:col-span-2">
                <dt className="text-wtx-muted">Origens autorizadas</dt>
                <dd className="mt-1 break-all">{status.allowed_origins.length ? status.allowed_origins.join(", ") : "Nenhuma (ASSISTANT_ALLOWED_ORIGINS)"}</dd>
              </div>
            </dl>
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-sm font-medium">Código para colar no site (antes de &lt;/body&gt;)</h3>
                <button className="btn-ghost" onClick={() => void copy()}>{copied ? <Check size={14} /> : <Copy size={14} />} {copied ? "Copiado" : "Copiar"}</button>
              </div>
              <pre className="overflow-x-auto rounded-lg bg-wtx-raised p-3 text-xs">{snippet}</pre>
              <p className="mt-2 text-xs text-wtx-muted">Opções no script: data-whatsapp="5538984016441", data-accent="#2f6bff", data-title="Assistente WTX".</p>
            </div>
          </>
        )}
      </section>

      <section className={`${card} space-y-3`}>
        <h2 className="font-semibold">WhatsApp (Meta Cloud API)</h2>
        {channel ? (
          <div className="flex flex-wrap gap-2">
            <Badge ok={channel.webhook_signature_configured} yes="Recebimento configurado" no="Recebimento não configurado" />
            <Badge ok={channel.whatsapp_send_enabled} yes="Envio habilitado" no="Envio não habilitado" />
          </div>
        ) : (
          <p className="text-sm text-wtx-muted">Estado indisponível para o seu plano ou papel.</p>
        )}
        <p className="text-xs text-wtx-muted">
          Requer no servidor: WHATSAPP_APP_SECRET, WHATSAPP_VERIFY_TOKEN, WHATSAPP_ACCESS_TOKEN e WHATSAPP_TENANT_PHONE_IDS, além da URL HTTPS pública do webhook registrada na Meta.
        </p>
      </section>
    </div>
  );
}
