import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { useAuth } from "../auth";
import { ErrorBanner, Empty, PageHeader, Spinner } from "../components/ui";
import { brl, relativeTime } from "../format";
import type { Dashboard } from "../types";

const PERIODS = [
  { days: 7, label: "7 dias" },
  { days: 30, label: "30 dias" },
  { days: 90, label: "90 dias" },
];

function Kpi({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="card p-4">
      <div className="text-xs text-wtx-muted">{label}</div>
      <div className="mt-1 text-2xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-0.5 text-[11px] text-wtx-muted">{hint}</div>}
    </div>
  );
}

const tooltipStyle = {
  background: "#1A1F28",
  border: "1px solid #232A35",
  borderRadius: 8,
  fontSize: 12,
  color: "#fff",
};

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
          <div className="flex rounded-lg border border-wtx-border bg-wtx-surface p-0.5" role="group" aria-label="Período">
            {PERIODS.map((p) => (
              <button
                key={p.days}
                onClick={() => setDays(p.days)}
                className={`rounded-md px-3 py-1.5 text-xs transition-colors ${days === p.days ? "bg-wtx-blue text-white" : "text-wtx-muted hover:text-wtx-text"}`}
              >
                {p.label}
              </button>
            ))}
          </div>
        }
      />
      <ErrorBanner error={error} />
      {!data && !error && <Spinner />}

      {data && k && (
        <div className="space-y-6">
          {empty && (
            <div className="rounded-lg border border-wtx-blue/30 bg-wtx-blue/10 px-4 py-3 text-sm text-blue-200">
              Ainda não há dados. Cadastre contatos em <b>Clientes</b> ou no <b>CRM</b> e os indicadores passam a ser calculados automaticamente.
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi label="Total de clientes" value={String(k.total_customers)} hint={`${k.total_contacts} contatos no total`} />
            <Kpi label="Novos leads" value={String(k.new_leads)} hint={`nos últimos ${days} dias`} />
            <Kpi label="Vendas realizadas" value={String(k.sales)} hint="movidas para Venda concluída" />
            <Kpi label="Receita registrada" value={brl(k.revenue)} hint="soma do valor dos negócios ganhos" />
            <Kpi label="Taxa de conversão" value={k.conversion_rate === null ? "—" : `${(k.conversion_rate * 100).toFixed(1)}%`} hint={k.conversion_rate === null ? "sem leads no período" : "leads do período que viraram venda"} />
            <Kpi label="Agendamentos" value={String(k.appointments)} hint="realizados ou em andamento no período" />
            <Kpi label="Próximos 7 dias" value={String(k.upcoming_appointments)} hint="agendamentos ativos" />
            <Kpi label="Atendimentos" value="—" hint="módulo disponível na Fase 4" />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <section className="card p-4">
              <h2 className="mb-3 text-sm font-semibold">Leads e vendas por dia</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.series} margin={{ top: 5, right: 8, left: -22, bottom: 0 }}>
                    <CartesianGrid stroke="#232A35" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="date" tick={{ fill: "#9AA3B2", fontSize: 11 }} tickFormatter={(d: string) => d.slice(8) + "/" + d.slice(5, 7)} minTickGap={24} stroke="#232A35" />
                    <YAxis allowDecimals={false} tick={{ fill: "#9AA3B2", fontSize: 11 }} stroke="#232A35" />
                    <Tooltip contentStyle={tooltipStyle} labelFormatter={(d: string) => new Date(`${d}T12:00:00`).toLocaleDateString("pt-BR")} />
                    <Line type="monotone" dataKey="new_leads" name="Novos leads" stroke="#3B82F6" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="sales" name="Vendas" stroke="#22C55E" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-2 flex gap-4 text-[11px] text-wtx-muted">
                <span className="flex items-center gap-1.5"><i className="inline-block h-0.5 w-4 bg-[#3B82F6]" /> Novos leads</span>
                <span className="flex items-center gap-1.5"><i className="inline-block h-0.5 w-4 bg-[#22C55E]" /> Vendas</span>
              </div>
            </section>

            <section className="card p-4">
              <h2 className="mb-3 text-sm font-semibold">Funil comercial (todos os contatos)</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.pipeline} layout="vertical" margin={{ top: 5, right: 16, left: 10, bottom: 0 }}>
                    <CartesianGrid stroke="#232A35" strokeDasharray="3 3" horizontal={false} />
                    <XAxis type="number" allowDecimals={false} tick={{ fill: "#9AA3B2", fontSize: 11 }} stroke="#232A35" />
                    <YAxis type="category" dataKey="label" width={130} tick={{ fill: "#9AA3B2", fontSize: 11 }} stroke="#232A35" />
                    <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "#1A1F28" }} formatter={(v: number, _n, item) => [`${v} · ${brl((item.payload as { value: string }).value)}`, "Contatos"]} />
                    <Bar dataKey="count" fill="#2563EB" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          </div>

          <section className="card">
            <h2 className="border-b border-wtx-border p-4 text-sm font-semibold">Atividades recentes</h2>
            {data.recent_activity.length === 0 ? (
              <div className="p-6 text-center text-sm text-wtx-muted">Nenhuma atividade registrada.</div>
            ) : (
              <ul className="divide-y divide-wtx-border">
                {data.recent_activity.map((a, i) => (
                  <li key={i} className="flex items-start gap-3 p-4 text-sm">
                    <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-wtx-blue" />
                    <div className="min-w-0 flex-1">
                      <div>
                        <span className="font-medium">{a.label}</span> · {a.contact}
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
