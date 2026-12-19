import { Download, Send, TriangleAlert } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { api, apiBlob, ApiError } from "../api";
import { useAuth } from "../auth";
import Markdown from "../components/Markdown";
import { Badge, ErrorBanner, PageHeader, Spinner } from "../components/ui";

type Metrics = {
  revenue: { mrr: string; arr: string; arpu: string | null; ltv: string | null; by_plan: { plan: string; customers: number; mrr: string }[] };
  customers: { total: number; paying: number; trialing: number; past_due: number; canceled: number; new_30d: number; new_prev_30d: number; canceled_30d: number };
  retention: { churn_30d_percent: number | null; trial_to_paid_30d_percent: number | null };
  acquisition: { cac: string | null; cac_note: string };
  ai: { tokens_30d: number; cost_30d_brl: string; cost_percent_of_mrr: number | null; gross_margin_estimate_brl: string | null; note: string };
};
type Alert = { level: "high" | "medium" | "low"; kind: string; message: string };
type Goal = { id: number; metric: string; label: string; target: string; current: string; percent: number };
type Row = { company_id: number; company: string; plan: string; status: string; monthly_value: string; users: number; tokens_30d: number; health: number; health_label: string; health_reasons: string };
type Data = { metrics: Metrics; alerts: Alert[]; goals: Goal[]; companies: Row[]; goal_options: Record<string, string> };

const brl = (v: string | number | null) => (v === null ? "—" : Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" }));
const n = (v: number) => v.toLocaleString("pt-BR");
const tone = (l: string) => (l === "saudável" ? "green" : l === "atenção" ? "amber" : "red");

function Kpi({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="card p-4">
      <p className="text-xs text-wtx-muted">{label}</p>
      <p className="mt-1 whitespace-nowrap text-xl font-semibold tabular-nums sm:text-2xl">{value}</p>
      {hint && <p className="mt-1 text-xs text-wtx-muted">{hint}</p>}
    </div>
  );
}

export default function Intelligence() {
  const { user } = useAuth();
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [question, setQuestion] = useState("");
  const [chat, setChat] = useState<{ q: string; a: string }[]>([]);
  const [asking, setAsking] = useState(false);
  const [goalMetric, setGoalMetric] = useState("mrr");
  const [goalTarget, setGoalTarget] = useState("");

  const load = useCallback(() => api<Data>("/billing/platform/intelligence/").then(setData).catch(setError), []);
  useEffect(() => { if (user?.is_platform_admin) void load(); }, [load, user?.is_platform_admin]);

  if (!user?.is_platform_admin) return <Navigate to="/" replace />;

  async function ask(e: FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (q.length < 3) return;
    setAsking(true);
    setError(null);
    try {
      const r = await api<{ answer: string }>("/billing/platform/intelligence/chat/", { method: "POST", body: JSON.stringify({ question: q }) });
      setChat((c) => [...c, { q, a: r.answer }]);
      setQuestion("");
    } catch (err) {
      setError(err);
    } finally {
      setAsking(false);
    }
  }

  async function download(fmt: "xlsx" | "csv") {
    try {
      const blob = await apiBlob(`/billing/platform/intelligence/export/?fmt=${fmt}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fmt === "csv" ? "wtx-empresas.csv" : "wtx-inteligencia.xlsx";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err);
    }
  }

  async function saveGoal(e: FormEvent) {
    e.preventDefault();
    try {
      const goals = await api<Goal[]>("/billing/platform/intelligence/goals/", { method: "PUT", body: JSON.stringify({ metric: goalMetric, target: goalTarget }) });
      setData((d) => (d ? { ...d, goals } : d));
      setGoalTarget("");
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error("Não foi possível salvar a meta."));
    }
  }

  if (!data) return <div><PageHeader title="Inteligência da plataforma" /><ErrorBanner error={error} />{!error && <Spinner />}</div>;
  const m = data.metrics;
  const growth = m.customers.new_30d - m.customers.new_prev_30d;

  return (
    <div className="space-y-8">
      <PageHeader
        title="Inteligência da plataforma"
        subtitle="Receita, retenção e saúde dos clientes, com dados reais do sistema. Só o superadministrador vê esta página."
        actions={<>
          <button className="btn-ghost border border-wtx-border" onClick={() => void download("xlsx")}><Download size={16} />Excel</button>
          <button className="btn-ghost border border-wtx-border" onClick={() => void download("csv")}><Download size={16} />CSV</button>
        </>}
      />
      <ErrorBanner error={error} />

      <section className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 lg:grid-cols-4" aria-label="Indicadores">
        <Kpi label="MRR" value={brl(m.revenue.mrr)} hint="Receita mensal recorrente" />
        <Kpi label="ARR" value={brl(m.revenue.arr)} hint="MRR × 12" />
        <Kpi label="ARPU" value={brl(m.revenue.arpu)} hint="Receita média por cliente pagante" />
        <Kpi label="LTV estimado" value={brl(m.revenue.ltv)} hint={m.revenue.ltv ? "ARPU ÷ churn mensal" : "Precisa de pelo menos 1 cancelamento"} />
        <Kpi label="Clientes pagantes" value={n(m.customers.paying)} hint={`${m.customers.trialing} em teste · ${m.customers.past_due} com pagamento pendente`} />
        <Kpi label="Novos em 30 dias" value={n(m.customers.new_30d)} hint={`${growth >= 0 ? "+" : ""}${growth} vs. 30 dias anteriores`} />
        <Kpi label="Churn (30 dias)" value={m.retention.churn_30d_percent === null ? "—" : `${m.retention.churn_30d_percent}%`} hint={`${m.customers.canceled_30d} cancelamento(s)`} />
        <Kpi label="Teste → pago (30 dias)" value={m.retention.trial_to_paid_30d_percent === null ? "—" : `${m.retention.trial_to_paid_30d_percent}%`} />
        <Kpi label="Custo de IA (30 dias)" value={brl(m.ai.cost_30d_brl)} hint={m.ai.cost_percent_of_mrr === null ? undefined : `${m.ai.cost_percent_of_mrr}% do MRR`} />
        <Kpi label="Tokens usados (30 dias)" value={n(m.ai.tokens_30d)} />
        <Kpi label="Margem bruta estimada" value={brl(m.ai.gross_margin_estimate_brl)} hint="MRR − custo de IA" />
        <Kpi label="CAC" value="—" hint="Sem custo de aquisição registrado" />
      </section>

      <section aria-label="Alertas">
        <h2 className="mb-3 text-lg font-semibold">Alertas</h2>
        {data.alerts.length === 0 ? (
          <p className="text-sm text-wtx-muted">Nenhum alerta agora.</p>
        ) : (
          <ul className="space-y-2">
            {data.alerts.map((a, i) => (
              <li key={i} className={`flex items-start gap-2 rounded-ctl border px-3 py-2 text-sm ${a.level === "high" ? "border-wtx-danger/40 bg-wtx-danger/10" : a.level === "medium" ? "border-wtx-warn/40 bg-wtx-warn/10" : "border-wtx-border bg-wtx-surface"}`}>
                <TriangleAlert size={16} className="mt-0.5 shrink-0" aria-hidden />{a.message}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-label="Metas">
        <h2 className="mb-3 text-lg font-semibold">Metas</h2>
        <div className="grid gap-3 md:grid-cols-3">
          {data.goals.map((g) => (
            <div key={g.id} className="card p-4">
              <p className="text-sm text-wtx-muted">{g.label}</p>
              <p className="mt-1 text-lg font-semibold">{Number(g.current).toLocaleString("pt-BR")} <span className="text-sm font-normal text-wtx-muted">/ {Number(g.target).toLocaleString("pt-BR")}</span></p>
              <div className="mt-2 h-2 overflow-hidden rounded bg-wtx-raised"><div className="h-full bg-wtx-blue" style={{ width: `${g.percent}%` }} /></div>
            </div>
          ))}
        </div>
        <form onSubmit={saveGoal} className="mt-3 flex flex-wrap items-center gap-2">
          <select className="input !w-auto" value={goalMetric} onChange={(e) => setGoalMetric(e.target.value)} aria-label="Métrica da meta">
            {Object.entries(data.goal_options).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <input className="input !w-40" type="number" min="1" step="any" placeholder="Meta" aria-label="Valor da meta" value={goalTarget} onChange={(e) => setGoalTarget(e.target.value)} required />
          <button className="btn-primary">Definir meta</button>
        </form>
      </section>

      <section aria-label="Saúde dos clientes" className="overflow-x-auto">
        <h2 className="mb-3 text-lg font-semibold">Saúde dos clientes</h2>
        <table className="w-full min-w-[720px] border-collapse text-sm">
          <thead><tr className="border-b border-wtx-border text-left text-wtx-muted">
            {["Empresa", "Plano", "Status", "Valor/mês", "Usuários", "Tokens 30d", "Saúde"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}
          </tr></thead>
          <tbody>
            {data.companies.map((r) => (
              <tr key={r.company_id} className="border-b border-wtx-border/60" title={r.health_reasons}>
                <td className="px-3 py-2">{r.company}</td><td className="px-3 py-2">{r.plan}</td><td className="px-3 py-2">{r.status}</td>
                <td className="px-3 py-2">{brl(r.monthly_value)}</td><td className="px-3 py-2">{r.users}</td><td className="px-3 py-2">{n(r.tokens_30d)}</td>
                <td className="px-3 py-2"><Badge tone={tone(r.health_label)}>{r.health} · {r.health_label}</Badge></td>
              </tr>
            ))}
            {data.companies.length === 0 && <tr><td colSpan={7} className="px-3 py-6 text-center text-wtx-muted">Nenhuma empresa cadastrada ainda.</td></tr>}
          </tbody>
        </table>
      </section>

      <section aria-label="Pergunte aos dados">
        <h2 className="mb-1 text-lg font-semibold">Pergunte aos dados</h2>
        <p className="mb-3 text-sm text-wtx-muted">O analista lê só números agregados (sem e-mails nem dados de clientes finais) e não executa ações.</p>
        <div className="space-y-4">
          {chat.map((c, i) => (
            <div key={i} className="space-y-2">
              <div className="ml-auto max-w-[85%] rounded-panel bg-wtx-blue/20 px-4 py-2 text-sm">{c.q}</div>
              <div className="card max-w-[95%] px-4 py-3 text-sm"><Markdown>{c.a}</Markdown></div>
            </div>
          ))}
        </div>
        <form onSubmit={ask} className="mt-3 flex gap-2">
          <input className="input flex-1" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ex.: quais clientes estão em risco de cancelar?" maxLength={1000} aria-label="Pergunta" />
          <button className="btn-primary" disabled={asking}><Send size={16} />{asking ? "Analisando…" : "Perguntar"}</button>
        </form>
      </section>
    </div>
  );
}
