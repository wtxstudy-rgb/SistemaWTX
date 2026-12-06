import { ArrowRight, Check, TriangleAlert } from "lucide-react";
import { PHASE_LABEL, type Run } from "../aiTypes";

const fmtCost = (r: Run) => (r.cost_known ? `US$ ${Number(r.cost_usd).toFixed(4)}` : "custo n/d");

/** Fluxo de uma execução: uma coluna por etapa; cada cartão é uma chamada a um agente. */
export default function ExecutionFlow({ runs, showDetails = true }: { runs: Run[]; showDetails?: boolean }) {
  const steps = new Map<number, Run[]>();
  [...runs].sort((a, b) => a.step - b.step || a.id - b.id).forEach((r) => steps.set(r.step, [...(steps.get(r.step) ?? []), r]));
  if (steps.size === 0) return <p className="text-xs text-wtx-muted">Nenhum agente foi acionado ainda.</p>;
  return (
    <div className="flex items-stretch gap-2 overflow-x-auto pb-2" aria-label="Fluxo de execução dos agentes">
      {[...steps.entries()].map(([step, items], i) => (
        <div key={step} className="flex items-center gap-2">
          {i > 0 && <ArrowRight size={14} className="shrink-0 text-wtx-muted" aria-hidden />}
          <div className="flex min-w-[170px] flex-col gap-2">
            {items.map((r) => (
              <div key={r.id} className={`rounded-lg border p-2.5 text-xs ${r.status === "failed" ? "border-wtx-danger/50 bg-wtx-danger/5" : "border-wtx-border bg-wtx-raised"}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{r.agent_name}</span>
                  {r.status === "failed" ? <TriangleAlert size={13} className="text-red-300" /> : <Check size={13} className="text-green-300" />}
                </div>
                <div className="mt-0.5 text-wtx-muted">{PHASE_LABEL[r.phase]}</div>
                {showDetails && (
                  <div className="mt-1.5 space-y-0.5 text-[11px] text-wtx-muted">
                    <div>
                      {r.provider || "—"} · {r.model || "—"}
                    </div>
                    <div>
                      {(r.input_tokens + r.output_tokens).toLocaleString("pt-BR")} tokens · {fmtCost(r)}
                    </div>
                    {r.fallback_from.length > 0 && <div className="text-amber-300">Fallback de: {r.fallback_from.join(", ")}</div>}
                    {r.status === "failed" && r.error && <div className="text-red-300">{r.error}</div>}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
