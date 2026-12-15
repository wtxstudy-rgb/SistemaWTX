import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { brl } from "../format";
import type { Dashboard } from "../types";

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

type Props = { series: Dashboard["series"]; pipeline: Dashboard["pipeline"] };

export default function OverviewCharts({ series, pipeline }: Props) {
  return (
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
            <LineChart data={series} margin={{ top: 5, right: 8, left: -22, bottom: 0 }}>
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
            <BarChart data={pipeline} layout="vertical" margin={{ top: 5, right: 16, left: 10, bottom: 0 }}>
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
  );
}
