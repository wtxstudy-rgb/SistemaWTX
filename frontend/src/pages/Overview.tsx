import { ChartNoAxesCombined } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { useAuth } from "../auth";
import GettingStarted from "../components/GettingStarted";
import { ErrorBanner, Empty, PageHeader, Spinner } from "../components/ui";
import { brl, relativeTime } from "../format";
import type { Dashboard } from "../types";

const PERIODS = [
  { days: 7, label: "7 dias" },
  { days: 30, label: "30 dias" },
  { days: 90, label: "90 dias" },
];

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="min-w-0 px-5 py-4">
      <div className="text-[13px] text-wtx-muted">{label}</div>
      <div className="mt-1 truncate text-[26px] font-semibold leading-tight tabular-nums">{value}</div>
      {hint && <div className="mt-1 text-xs leading-snug text-wtx-muted">{hint}</div>}
    </div>
  );
}

const tooltipStyle = {
  background: "#1C232E",
  border: "1px solid #2A3340",
  borderRadius: 8,
  fontSize: 12,
  color: "#E9EDF3",
};
const AXIS = { fill: "#8E99AB", fontSize: 12 };
const LINE_LEADS = "#5588FF";
const LINE_SALES = "#34C77B";

export default function Overview() {
  const { user } = useAuth();
  const [days, setDays] = useState(30);
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!user?.company) return;
    let cancelled = false;
    setError(null);
    api<Dashboard>(`/dashboard/?days=${days}`)
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(e));
    return () => {
      cancelled = true;
    };
  }, [days, user?.company]);

  if (!user?.company) {
    return <Empty>Você está na conta da plataforma WTX. O painel de indicadores pertence a cada empresa.</Empty>;
  }

  const k = data?.kpis;
  const empty = data && k && k.total_contacts === 0 && k.appointments === 0;

  return (
    <div>
      <PageHeader
        title="Visão geral"
        subtitle={user.company_name ?? undefined}
        actions={
          <div className="flex rounded-ctl border border-wtx-border bg-wtx-surface p-0.5" role="group" aria-label="Período">
            {PERIODS.map((p) => (
              <button
                key={p.days}
                onClick={() => setDays(p.days)}
                aria-pressed={days === p.days}
                className={`rounded-md px-3 py-1.5 text-[13px] transition-colors ${days === p.days ? "bg-wtx-raised font-medium text-white" : "text-wtx-muted hover:text-wtx-text"}`}
              >
                {p.label}
              </button>
            ))}
          </div>
        }
      />
      <GettingStarted />
      <ErrorBanner error={error} />
      {!data && !error && <Spinner />}

      {data && k && (
        <div className="space-y-5">
          <section className="card ledger overflow-hidden" aria-label="Indicadores do período">
            <div className="grid grid-cols-2 lg:grid-cols-4 [&>*:nth-child(2n)]:border-l [&>*:nth-child(2n)]:border-wtx-border/70 lg:[&>*]:border-l lg:[&>*:first-child]:border-l-0 lg:[&>*]:border-wtx-border/70 [&>*:nth-child(n+3)]:border-t [&>*:nth-child(n+3)]:border-wtx-border/70 lg:[&>*:nth-child(n+3)]:border-t-0">
              <Stat label="Receita registrada" value={brl(k.revenue)} hint="soma dos negócios movidos para Venda concluída" />
              <Stat label="Vendas realizadas" value={String(k.sales)} hint={`nos últimos ${days} dias`} />
              <Stat label="Novos leads" value={String(k.new_leads)} hint={`nos últimos ${days} dias`} />
              <Stat label="Taxa de conversão" value={k.conversion_rate === null ? "—" : `${(k.conversion_rate * 100).toFixed(1)}%`} hint={k.conversion_rate === null ? "sem leads no período" : "dos leads do período que viraram venda"} />
            </div>
            <div className="grid grid-cols-2 lg:grid-cols-4 [&>*:nth-child(2n)]:border-l [&>*:nth-child(2n)]:border-wtx-border/70 lg:[&>*]:border-l lg:[&>*:first-child]:border-l-0 lg:[&>*]:border-wtx-border/70 [&>*:nth-child(n+3)]:border-t [&>*:nth-child(n+3)]:border-wtx-border/70 lg:[&>*:nth-child(n+3)]:border-t-0">
              <Stat label="Clientes" value={String(k.total_customers)} hint={`${k.total_contacts} contatos no total`} />
              <Stat label="Agendamentos" value={String(k.appointments)} hint="realizados ou em andamento" />
              <Stat label="Próximos 7 dias" value={String(k.upcoming_appointments)} hint="agendamentos ativos" />
              <Stat label="Atendimentos" value={k.support_conversations === null ? "—" : String(k.support_conversations)} hint="conversas com mensagem no período" />
            </div>
          </section>

          {empty ? (
            <Empty
              icon={ChartNoAxesCombined}
              action={
                <div className="flex flex-wrap justify-center gap-2">
                  <Link to="/clientes" className="btn-primary">Cadastrar um cliente</Link>
                  <Link to="/crm" className="btn-secondary">Abrir o CRM</Link>
                </div>
              }
            >
              Os gráficos aparecem quando houver contatos ou agendamentos. Cadastre o primeiro e os indicadores passam a ser calculados sozinhos.
            </Empty>
          ) : (
            <div className="grid gap-5 lg:grid-cols-2">
              <section className="card p-5">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-[15px] font-semibold">Leads e vendas por dia</h2>
                  <div className="flex gap-4 text-xs text-wtx-muted">
                    <span className="flex items-center gap-1.5"><i className="inline-block h-0.5 w-4" style={{ background: LINE_LEADS }} /> Novos leads</span>
                    <span className="flex items-center gap-1.5"><i className="inline-block h-0.5 w-4" style={{ background: LINE_SALES }} /> Vendas</span>
                  </div>
                </div>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={data.series} margin={{ top: 5, right: 8, left: -22, bottom: 0 }}>
                      <CartesianGrid stroke="#2A3340" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="date" tick={AXIS} tickFormatter={(d: string) => d.slice(8) + "/" + d.slice(5, 7)} minTickGap={24} stroke="#2A3340" />
                      <YAxis allowDecimals={false} tick={AXIS} stroke="#2A3340" />
                      <Tooltip contentStyle={tooltipStyle} labelFormatter={(d: string) => new Date(`${d}T12:00:00`).toLocaleDateString("pt-BR")} />
                      <Line type="monotone" dataKey="new_leads" name="Novos leads" stroke={LINE_LEADS} strokeWidth={2} dot={false} />
                      <Line type="monotone" dataKey="sales" name="Vendas" stroke={LINE_SALES} strokeWidth={2} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </section>

              <section className="card p-5">
                <h2 className="mb-4 text-[15px] font-semibold">Funil comercial</h2>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.pipeline} layout="vertical" margin={{ top: 5, right: 16, left: 10, bottom: 0 }}>
                      <CartesianGrid stroke="#2A3340" strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" allowDecimals={false} tick={AXIS} stroke="#2A3340" />
                      <YAxis type="category" dataKey="label" width={130} tick={AXIS} stroke="#2A3340" />
                      <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "#1C232E" }} formatter={(v: number, _n, item) => [`${v} · ${brl((item.payload as { value: string }).value)}`, "Contatos"]} />
                      <Bar dataKey="count" fill="#2F6BFF" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>
            </div>
          )}

          <section className="card">
            <h2 className="border-b border-wtx-border/70 px-5 py-4 text-[15px] font-semibold">Atividades recentes</h2>
            {data.recent_activity.length === 0 ? (
              <div className="p-6 text-center text-sm text-wtx-muted">Quando você registrar interações com clientes, elas aparecem aqui.</div>
            ) : (
              <ul className="divide-y divide-wtx-border/70">
                {data.recent_activity.map((a, i) => (
                  <li key={i} className="flex items-start gap-3 px-5 py-3.5 text-sm">
                    <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-wtx-blue" aria-hidden />
                    <div className="min-w-0 flex-1">
                      <div>
                        <span className="font-medium">{a.label}</span> <span className="text-wtx-muted">com</span> {a.contact}
                      </div>
                      {a.text && <div className="truncate text-xs text-wtx-muted">{a.text}</div>}
                    </div>
                    <span className="shrink-0 text-xs text-wtx-muted">{relativeTime(a.at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
