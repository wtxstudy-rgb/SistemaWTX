import { CheckCircle2, KeyRound, Link2, Loader2, PlugZap, Sparkles, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import {
  agentLabel, MODE_LABEL, STATUS_LABEL, type ActivityItem, type Agent, type AISettings, type Execution, type Provider, type Usage,
} from "../aiTypes";
import ExecutionFlow from "../components/ExecutionFlow";
import { OR_STORAGE_KEY } from "./OpenRouterCallback";
import { Badge, Empty, ErrorBanner, Field, PageHeader, Spinner } from "../components/ui";

const TABS = ["Consumo", "Agentes", "Provedores", "Atividade", "Configurações"] as const;
type Tab = (typeof TABS)[number];
const n = (v: number) => v.toLocaleString("pt-BR");
const usd = (v: string | number) => `US$ ${Number(v).toFixed(4)}`;

export default function AIControl() {
  const { user } = useAuth();
  const canManage = user?.role === "admin";
  const canSeeCompany = user?.role === "admin" || user?.role === "manager";
  const tabs = TABS.filter((t) => canSeeCompany || t === "Agentes");
  const [tab, setTab] = useState<Tab>(tabs[0]);
  return (
    <div>
      <PageHeader title="Controle da IA" subtitle="Agentes, provedores, consumo de tokens e custos da sua empresa." />
      <div className="mb-5 flex gap-1 overflow-x-auto border-b border-wtx-border" role="tablist">
        {tabs.map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm ${tab === t ? "border-wtx-blue text-white" : "border-transparent text-wtx-muted hover:text-wtx-text"}`}
          >
            {t}
          </button>
        ))}
      </div>
      {tab === "Consumo" && <UsageTab />}
      {tab === "Agentes" && <AgentsTab canManage={canManage} />}
      {tab === "Provedores" && <ProvidersTab canManage={canManage} />}
      {tab === "Atividade" && <ActivityTab />}
      {tab === "Configurações" && <SettingsTab canManage={canManage} />}
    </div>
  );
}

function useLoad<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const reload = useCallback(async () => {
    try {
      setData(await api<T>(path));
      setError(null);
    } catch (e) {
      setError(e);
    }
  }, [path]);
  useEffect(() => {
    void reload();
  }, [reload]);
  return { data, error, reload, setData, setError };
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="card p-4">
      <div className="text-xs text-wtx-muted">{label}</div>
      <div className="mt-1 text-xl font-semibold">{value}</div>
      {hint && <div className="mt-0.5 text-[11px] text-wtx-muted">{hint}</div>}
    </div>
  );
}

function UsageTab() {
  const { data, error } = useLoad<Usage>("/ai/usage/?days=30");
  if (error) return <ErrorBanner error={error} />;
  if (!data) return <Spinner />;
  const m = data.month;
  const pct = m.token_limit ? Math.min(100, Math.round((m.tokens / m.token_limit) * 100)) : 0;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Tokens no mês" value={n(m.tokens)} hint={`${n(m.input_tokens)} entrada · ${n(m.output_tokens)} saída`} />
        <Stat label="Franquia do plano" value={`${pct}%`} hint={`de ${n(m.token_limit)} tokens`} />
        <Stat label="Custo estimado no mês" value={usd(m.cost_usd)} hint={m.calls_without_price ? `${m.calls_without_price} chamada(s) sem preço conhecido não entram` : "estimativa, não é a fatura do provedor"} />
        <Stat label="Chamadas aos agentes" value={n(m.calls)} hint={`${n(data.executions.completed ?? 0)} execuções concluídas`} />
      </div>
      <div className="h-2 overflow-hidden rounded bg-wtx-raised" aria-hidden>
        <div className={`h-full ${pct >= 90 ? "bg-wtx-danger" : "bg-wtx-blue"}`} style={{ width: `${pct}%` }} />
      </div>
      <div className="card p-4">
        <h3 className="mb-3 text-sm font-medium">Tokens por dia (30 dias)</h3>
        <div className="h-52">
          <ResponsiveContainer>
            <BarChart data={data.daily}>
              <CartesianGrid stroke="#2A3340" vertical={false} />
              <XAxis dataKey="date" tickFormatter={(d: string) => d.slice(8) + "/" + d.slice(5, 7)} stroke="#8E99AB" fontSize={11} />
              <YAxis stroke="#8E99AB" fontSize={11} width={45} />
              <Tooltip contentStyle={{ background: "#131821", border: "1px solid #232A35", borderRadius: 8 }} formatter={(v: number) => [n(v), "tokens"]} />
              <Bar dataKey="tokens" fill="#2F6BFF" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Breakdown title="Por agente" rows={data.by_agent.map((r) => ({ key: r.agent, ...r }))} />
        <Breakdown title="Por provedor" rows={data.by_provider.map((r) => ({ key: r.provider || "—", ...r }))} />
      </div>
    </div>
  );
}

function Breakdown({ title, rows }: { title: string; rows: { key: string; calls: number; tokens: number; cost_usd: string }[] }) {
  return (
    <div className="card overflow-x-auto p-4">
      <h3 className="mb-2 text-sm font-medium">{title}</h3>
      {rows.length === 0 ? (
        <p className="text-xs text-wtx-muted">Sem uso neste mês.</p>
      ) : (
        <table className="w-full text-xs">
          <thead className="text-left text-wtx-muted"><tr><th className="pb-1">Nome</th><th>Chamadas</th><th>Tokens</th><th>Custo est.</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className="border-t border-wtx-border"><td className="py-1.5">{r.key}</td><td>{n(r.calls)}</td><td>{n(r.tokens)}</td><td>{usd(r.cost_usd)}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function AgentsTab({ canManage }: { canManage: boolean }) {
  const { data, error, setData, setError } = useLoad<Agent[]>("/ai/agents/");
  const [providers, setProviders] = useState<Provider[]>([]);
  useEffect(() => {
    if (canManage) api<Provider[]>("/ai/providers/").then(setProviders).catch(() => setProviders([]));
  }, [canManage]);
  const [saving, setSaving] = useState<string | null>(null);

  async function patch(code: string, body: Partial<Agent>) {
    setSaving(code);
    try {
      const updated = await api<Agent>(`/ai/agents/${code}/`, { method: "PATCH", body: JSON.stringify(body) });
      setData((cur) => (cur ? cur.map((a) => (a.code === code ? updated : a)) : cur));
      setError(null);
    } catch (e) {
      setError(e);
    } finally {
      setSaving(null);
    }
  }

  if (!data) return error ? <ErrorBanner error={error} /> : <Spinner />;
  const providerOptions = providers.filter((p) => p.configured || p.simulated);
  return (
    <div>
      <ErrorBanner error={error} />
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-wtx-muted">
            <tr><th className="p-3 font-medium">Agente</th><th className="px-2 font-medium">Ativo</th><th className="px-2 font-medium">Colabora</th>{canManage && <><th className="px-2 font-medium">Provedor</th><th className="px-3 font-medium">Modelo</th></>}</tr>
          </thead>
          <tbody>
            {data.map((a) => (
              <tr key={a.code} className="border-t border-wtx-border align-top">
                <td className="p-3"><div className="font-medium">{agentLabel(a.name)}</div><div className="max-w-xs text-xs text-wtx-muted">{a.role}</div></td>
                <td className="px-2 pt-3"><input type="checkbox" checked={a.is_enabled} disabled={!canManage || saving === a.code || a.code === "master"} onChange={(e) => void patch(a.code, { is_enabled: e.target.checked })} aria-label={`${a.name} ativo`} /></td>
                <td className="px-2 pt-3"><input type="checkbox" checked={a.can_collaborate} disabled={!canManage || saving === a.code || a.code === "master"} onChange={(e) => void patch(a.code, { can_collaborate: e.target.checked })} aria-label={`${a.name} colabora`} /></td>
                {canManage && (
                  <>
                    <td className="px-2 py-2">
                      <select className="input !py-1.5 text-xs" value={a.provider ?? ""} onChange={(e) => void patch(a.code, { provider: e.target.value })} aria-label={`Provedor de ${a.name}`}>
                        <option value="">Automático (por prioridade)</option>
                        {providerOptions.map((p) => <option key={p.code} value={p.code}>{p.label}</option>)}
                      </select>
                    </td>
                    <td className="px-3 py-2"><ModelInput value={a.model ?? ""} onSave={(model) => void patch(a.code, { model })} /></td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-wtx-muted">O WTX Master é obrigatório. Cada agente só aconselha e analisa: nenhuma ação sobre clientes, vendas ou agenda é executada pela IA.</p>
    </div>
  );
}

function ModelInput({ value, onSave }: { value: string; onSave: (v: string) => void }) {
  const [v, setV] = useState(value);
  return <input className="input !py-1.5 text-xs" value={v} placeholder="padrão do provedor" onChange={(e) => setV(e.target.value)} onBlur={() => v !== value && onSave(v.trim())} aria-label="Modelo" />;
}

type AIStatus = { ready: boolean; providers: number; simulated: boolean; platform: boolean };

function ProvidersTab({ canManage }: { canManage: boolean }) {
  const { data, error, reload, setError } = useLoad<Provider[]>("/ai/providers/");
  const [editing, setEditing] = useState<string | null>(null);
  const [advanced, setAdvanced] = useState(false);
  const [status, setStatus] = useState<AIStatus | null>(null);
  const [connecting, setConnecting] = useState(false);
  const loadStatus = useCallback(() => api<AIStatus>("/ai/status/").then(setStatus).catch(() => setStatus(null)), []);
  useEffect(() => { void loadStatus(); }, [loadStatus]);

  // Recebe o código da janela do OpenRouter (por mensagem ou pelo armazenamento do navegador) e conclui a conexão.
  useEffect(() => {
    let done = false;
    async function finish(code: string, state: string) {
      if (done) return;
      done = true;
      try {
        await api("/ai/openrouter/finish/", { method: "POST", body: JSON.stringify({ code, state }) });
        setError(null);
        await Promise.all([reload(), loadStatus()]);
      } catch (err) {
        setError(err);
      } finally {
        setConnecting(false);
        done = false;
      }
    }
    function onMessage(e: MessageEvent) {
      if (e.origin !== window.location.origin || e.data?.type !== OR_STORAGE_KEY) return;
      void finish(String(e.data.code), String(e.data.state));
    }
    function onStorage(e: StorageEvent) {
      if (e.key !== OR_STORAGE_KEY || !e.newValue) return;
      try {
        const v = JSON.parse(e.newValue);
        localStorage.removeItem(OR_STORAGE_KEY);
        void finish(String(v.code), String(v.state));
      } catch { /* ignora */ }
    }
    window.addEventListener("message", onMessage);
    window.addEventListener("storage", onStorage);
    return () => { window.removeEventListener("message", onMessage); window.removeEventListener("storage", onStorage); };
  }, [reload, loadStatus, setError]);

  async function connectOpenRouter() {
    setConnecting(true);
    setError(null);
    // A janela é aberta já no clique (senão o navegador a bloqueia) e só depois recebe o endereço do OpenRouter.
    const popup = window.open("", "wtx-openrouter", "width=520,height=720");
    try {
      const r = await api<{ auth_url: string }>("/ai/openrouter/start/", {
        method: "POST", body: JSON.stringify({ callback_url: `${window.location.origin}/conectar-ia` }),
      });
      if (!popup) throw new Error("O navegador bloqueou a janela de login. Libere pop-ups para este site e tente de novo.");
      popup.location.href = r.auth_url;
      // Se o cliente fechar a janela sem concluir, o botão volta ao normal (com uma folga para o código chegar).
      const timer = window.setInterval(() => {
        if (popup.closed) {
          window.clearInterval(timer);
          window.setTimeout(() => setConnecting(false), 3000);
        }
      }, 800);
    } catch (err) {
      popup?.close();
      setConnecting(false);
      setError(err);
    }
  }

  if (!data) return error ? <ErrorBanner error={error} /> : <Spinner />;
  const openrouter = data.find((p) => p.code === "openrouter");
  const own = data.filter((p) => p.code !== "openrouter");
  const ownConfigured = own.some((p) => p.configured && p.is_enabled);
  return (
    <div className="space-y-3">
      <ErrorBanner error={error} />
      <div className="card p-4">
        <div className="flex flex-wrap items-center gap-3">
          <Sparkles size={18} className="text-wtx-blue" />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2 font-medium">
              Sua inteligência artificial
              {status?.ready && !status.simulated ? <Badge tone="green">Pronta para usar</Badge> : status?.simulated ? <Badge tone="amber">Simulada</Badge> : <Badge>Não configurada</Badge>}
            </div>
            <div className="text-xs text-wtx-muted">
              {openrouter?.configured && openrouter.is_enabled
                ? `Conectada ao OpenRouter (chave terminada em ${openrouter.key_hint}). O uso sai dos créditos da sua conta lá.`
                : ownConfigured
                  ? "Usando as chaves que você cadastrou abaixo."
                  : status?.platform
                    ? "Já está funcionando: a IA da WTX está ativa e o uso conta na franquia mensal do seu plano. Nada para configurar."
                    : "Conecte sua conta para começar. Leva alguns segundos e você não precisa copiar chave nenhuma."}
            </div>
          </div>
          {canManage && (
            openrouter?.configured ? (
              <button className="btn-ghost !py-1.5 text-xs hover:!text-red-300" onClick={async () => {
                if (!confirm("Desconectar o OpenRouter?")) return;
                try { await api("/ai/providers/openrouter/", { method: "DELETE" }); await Promise.all([reload(), loadStatus()]); } catch (err) { setError(err); }
              }}>Desconectar</button>
            ) : (
              <button className="btn-primary" onClick={() => void connectOpenRouter()} disabled={connecting}>
                {connecting ? <Loader2 size={14} className="animate-spin" /> : <Link2 size={14} />} Conectar com OpenRouter
              </button>
            )
          )}
        </div>
        <p className="mt-3 text-[11px] text-wtx-muted">
          O OpenRouter dá acesso a vários modelos (Claude, GPT, Gemini e outros) com uma conta só. Você faz login e autoriza; o sistema escolhe o melhor modelo automaticamente.
          Sua chave fica criptografada no servidor e nunca aparece na tela.
        </p>
      </div>
      <button className="text-xs text-wtx-muted underline hover:text-wtx-text" onClick={() => setAdvanced(!advanced)}>
        {advanced ? "Ocultar" : "Avançado: usar minhas próprias chaves de API"}
      </button>
      {advanced && (
        <>
          <p className="text-xs text-wtx-muted">
            Para quem já tem chave em algum provedor. Elas ficam criptografadas no servidor e nunca voltam para o navegador.
            Se um provedor falhar, o próximo por prioridade assume automaticamente.
          </p>
          {own.map((p) => (
            <ProviderCard key={p.code} p={p} canManage={canManage} editing={editing === p.code} setEditing={(v) => setEditing(v ? p.code : null)} onChanged={reload} onError={setError} />
          ))}
        </>
      )}
    </div>
  );
}

function ProviderCard({ p, canManage, editing, setEditing, onChanged, onError }: {
  p: Provider; canManage: boolean; editing: boolean; setEditing: (v: boolean) => void; onChanged: () => Promise<void>; onError: (e: unknown) => void;
}) {
  const [key, setKey] = useState("");
  const [model, setModel] = useState(p.custom_model ? p.model : "");
  const [priority, setPriority] = useState(String(p.priority));
  const [inPrice, setInPrice] = useState(p.input_price_per_mtok ?? "");
  const [outPrice, setOutPrice] = useState(p.output_price_per_mtok ?? "");
  const [busy, setBusy] = useState(false);
  const [testResult, setTestResult] = useState<string | null>(null);

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api(`/ai/providers/${p.code}/`, {
        method: "PUT",
        body: JSON.stringify({
          ...(key ? { api_key: key } : {}), default_model: model, priority: Number(priority) || 10,
          input_price_per_mtok: inPrice === "" ? null : inPrice, output_price_per_mtok: outPrice === "" ? null : outPrice,
        }),
      });
      setKey("");
      setEditing(false);
      onError(null);
      await onChanged();
    } catch (err) {
      onError(err);
    } finally {
      setBusy(false);
    }
  }

  async function toggle() {
    try {
      await api(`/ai/providers/${p.code}/`, { method: "PUT", body: JSON.stringify({ is_enabled: !p.is_enabled }) });
      await onChanged();
    } catch (err) {
      onError(err);
    }
  }

  async function test() {
    setBusy(true);
    setTestResult(null);
    try {
      const r = await api<{ ok: boolean; error: string; model: string }>(`/ai/providers/${p.code}/test/`, { method: "POST" });
      setTestResult(r.ok ? `Conexão ok (modelo ${r.model}).` : r.error);
      await onChanged();
    } catch (err) {
      onError(err);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!confirm(`Remover a chave de ${p.label}?`)) return;
    try {
      await api(`/ai/providers/${p.code}/`, { method: "DELETE" });
      await onChanged();
    } catch (err) {
      onError(err);
    }
  }

  const status = p.simulated ? <Badge tone="amber">Simulado</Badge> : !p.configured ? <Badge>Sem chave</Badge>
    : p.last_status === "ok" ? <Badge tone="green">Funcionando</Badge> : p.last_status === "error" ? <Badge tone="red">Erro</Badge> : <Badge tone="blue">Não testado</Badge>;

  return (
    <div className="card p-4">
      <div className="flex flex-wrap items-center gap-3">
        <KeyRound size={16} className="text-wtx-muted" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 font-medium">{p.label} {status} {p.configured && !p.simulated && !p.is_enabled && <Badge>Desativado</Badge>}</div>
          <div className="text-xs text-wtx-muted">
            Modelo: {p.model}{p.configured && !p.simulated && ` · chave terminada em ${p.key_hint} · prioridade ${p.priority}`}
          </div>
          {p.simulated && <div className="text-xs text-amber-300">Respostas fictícias para teste do fluxo; nenhum provedor real é consultado. Só existe em modo de desenvolvimento.</div>}
          {p.last_status === "error" && p.last_error && <div className="mt-1 text-xs text-red-300">{p.last_error}</div>}
          {testResult && <div className="mt-1 text-xs text-wtx-muted">{testResult}</div>}
        </div>
        {canManage && !p.simulated && (
          <div className="flex flex-wrap gap-1">
            {p.configured && (
              <>
                <button className="btn-ghost !py-1.5 text-xs" onClick={() => void test()} disabled={busy}>{busy ? <Loader2 size={13} className="animate-spin" /> : <PlugZap size={13} />} Testar</button>
                <button className="btn-ghost !py-1.5 text-xs" onClick={() => void toggle()}>{p.is_enabled ? "Desativar" : "Ativar"}</button>
              </>
            )}
            <button className="btn-ghost !py-1.5 text-xs" onClick={() => setEditing(!editing)}>{p.configured ? "Editar" : "Configurar"}</button>
            {p.configured && <button className="btn-ghost !py-1.5 text-xs hover:!text-red-300" onClick={() => void remove()} aria-label={`Remover ${p.label}`}><Trash2 size={13} /></button>}
          </div>
        )}
      </div>
      {editing && (
        <form onSubmit={save} className="mt-4 grid gap-3 border-t border-wtx-border pt-4 sm:grid-cols-2">
          <Field label={p.configured ? "Nova chave de API (deixe vazio para manter)" : "Chave de API"}>
            <input className="input" type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} required={!p.configured} minLength={8} />
          </Field>
          <Field label="Modelo" hint={`Vazio = padrão (${p.default_model})`}>
            <input className="input" value={model} onChange={(e) => setModel(e.target.value)} placeholder={p.default_model} />
          </Field>
          <Field label="Prioridade (menor = primeiro)"><input className="input" type="number" min={1} max={99} value={priority} onChange={(e) => setPriority(e.target.value)} /></Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Preço entrada US$/1M tok"><input className="input" type="number" step="0.0001" min={0} value={inPrice} onChange={(e) => setInPrice(e.target.value)} /></Field>
            <Field label="Preço saída US$/1M tok"><input className="input" type="number" step="0.0001" min={0} value={outPrice} onChange={(e) => setOutPrice(e.target.value)} /></Field>
          </div>
          <p className="text-[11px] text-wtx-muted sm:col-span-2">Os preços servem só para estimar o custo; confira na página oficial do provedor. Sem preço conhecido, o custo aparece como “n/d”.</p>
          <div className="sm:col-span-2"><button className="btn-primary" disabled={busy}>{busy && <Loader2 size={14} className="animate-spin" />} Salvar</button></div>
        </form>
      )}
    </div>
  );
}

function ActivityTab() {
  const { data, error } = useLoad<{ results: ActivityItem[] }>("/ai/activity/");
  const [open, setOpen] = useState<Execution | null>(null);
  const [loadingId, setLoadingId] = useState<number | null>(null);
  const [err, setErr] = useState<unknown>(null);
  if (!data) return error ? <ErrorBanner error={error} /> : <Spinner />;

  async function show(id: number) {
    setLoadingId(id);
    try {
      setOpen(await api<Execution>(`/ai/executions/${id}/`));
    } catch (e) {
      setErr(e);
    } finally {
      setLoadingId(null);
    }
  }
  if (data.results.length === 0) return <Empty>Nenhuma execução ainda. Converse no Assistente de IA para ver o histórico aqui.</Empty>;
  return (
    <div className="space-y-4">
      <ErrorBanner error={err} />
      {open && (
        <div className="card p-4">
          <div className="mb-3 flex items-center justify-between"><h3 className="text-sm font-medium">Fluxo da execução #{open.id}</h3><button className="btn-ghost !py-1 text-xs" onClick={() => setOpen(null)}>Fechar</button></div>
          <ExecutionFlow runs={open.runs} />
        </div>
      )}
      <div className="card overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="text-left text-wtx-muted"><tr><th className="p-3">Quando</th><th>Usuário</th><th>Modo</th><th>Status</th><th>Agentes</th><th>Tokens</th><th>Custo est.</th><th /></tr></thead>
          <tbody>
            {data.results.map((x) => (
              <tr key={x.id} className="border-t border-wtx-border">
                <td className="p-3 whitespace-nowrap">{new Date(x.created_at).toLocaleString("pt-BR")}</td>
                <td>{x.user_email}</td>
                <td>{MODE_LABEL[x.mode]}</td>
                <td><Badge tone={x.status === "failed" ? "red" : x.status === "completed" ? "green" : "neutral"}>{STATUS_LABEL[x.status]}</Badge></td>
                <td>{x.agents.length}</td>
                <td>{n(x.total_input_tokens + x.total_output_tokens)}</td>
                <td>{usd(x.total_cost_usd)}</td>
                <td><button className="btn-ghost !py-1 text-xs" onClick={() => void show(x.id)}>{loadingId === x.id ? <Loader2 size={12} className="animate-spin" /> : "Fluxo"}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-[11px] text-wtx-muted">Por privacidade, o conteúdo das conversas não aparece aqui: somente métricas.</p>
    </div>
  );
}

function SettingsTab({ canManage }: { canManage: boolean }) {
  const { data, error, setData, setError } = useLoad<AISettings>("/ai/settings/");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  if (!data) return error ? <ErrorBanner error={error} /> : <Spinner />;

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!data) return;
    setSaving(true);
    setSaved(false);
    try {
      const res = await api<AISettings>("/ai/settings/", {
        method: "PATCH",
        body: JSON.stringify({ ...data, monthly_cost_limit_usd: data.monthly_cost_limit_usd === "" ? null : data.monthly_cost_limit_usd }),
      });
      setData(res);
      setError(null);
      setSaved(true);
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error("Erro ao salvar."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} className="card max-w-xl space-y-5 p-5">
      <ErrorBanner error={error} />
      <label className="flex items-start gap-3 text-sm">
        <input type="checkbox" className="mt-1" checked={data.share_business_data} disabled={!canManage} onChange={(e) => setData({ ...data, share_business_data: e.target.checked })} />
        <span>
          Permitir que os agentes vejam indicadores do meu negócio
          <span className="block text-xs text-wtx-muted">
            Envia ao provedor de IA apenas números agregados (contagem de contatos, funil, vendas e receita dos últimos 30 dias, agendamentos). Nunca envia nomes, e-mails, telefones ou anotações de clientes. Desligado por padrão.
          </span>
        </span>
      </label>
      <Field label="Máximo de especialistas por execução colaborativa">
        <input className="input !w-24" type="number" min={1} max={6} value={data.max_agents_per_run} disabled={!canManage} onChange={(e) => setData({ ...data, max_agents_per_run: Number(e.target.value) })} />
      </Field>
      <Field label="Limite mensal de custo estimado (US$)" hint="Vazio = sem limite de custo (a franquia de tokens do plano continua valendo). Ao atingir, novas execuções são bloqueadas.">
        <input className="input !w-40" type="number" min={0} step="0.01" value={data.monthly_cost_limit_usd ?? ""} disabled={!canManage} onChange={(e) => setData({ ...data, monthly_cost_limit_usd: e.target.value === "" ? null : e.target.value })} />
      </Field>
      {canManage ? (
        <div className="flex items-center gap-3">
          <button className="btn-primary" disabled={saving}>{saving && <Loader2 size={14} className="animate-spin" />} Salvar</button>
          {saved && <span className="inline-flex items-center gap-1 text-xs text-green-300"><CheckCircle2 size={14} /> Salvo</span>}
        </div>
      ) : (
        <p className="text-xs text-wtx-muted">Somente administradores alteram estas configurações.</p>
      )}
    </form>
  );
}
