import { Check, TriangleAlert } from "lucide-react";
import { agentLabel, PHASE_LABEL, type Run } from "../aiTypes";

const fmtCost = (r: Run) => (r.cost_known ? `US$ ${Number(r.cost_usd).toFixed(4)}` : "custo n/d");
const providerName = (code: string) => (code === "mock" ? "simulado" : code || "—");

function Node({ run, showDetails }: { run: Run; showDetails: boolean }) {
  const failed = run.status === "failed";
  const running = run.status === "running";
  return (
    <div
      className={`min-w-[176px] rounded-ctl border px-3 py-2.5 text-xs ${
        failed ? "border-wtx-danger/50 bg-wtx-danger/5" : running ? "animate-node-pulse border-wtx-blue bg-wtx-blue/10" : "border-wtx-border bg-wtx-raised"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-[13px] font-medium">{agentLabel(run.agent_name)}</span>
        {failed ? (
          <TriangleAlert size={13} className="text-wtx-danger" aria-label="Falhou" />
        ) : running ? (
          <span className="h-2 w-2 rounded-full bg-wtx-blue" aria-label="Em andamento" />
        ) : (
          <Check size={13} className="text-wtx-success" aria-label="Concluído" />
        )}
      </div>
      <div className="mt-0.5 text-wtx-blue-text">{PHASE_LABEL[run.phase]}</div>
      {showDetails && (
        <div className="mt-2 space-y-0.5 text-wtx-muted">
          <div>
            {providerName(run.provider)} · {run.model || "—"}
          </div>
          <div>
            {(run.input_tokens + run.output_tokens).toLocaleString("pt-BR")} tokens · {fmtCost(run)}
          </div>
          {run.fallback_from.length > 0 && <div className="text-amber-300">Fallback de: {run.fallback_from.join(", ")}</div>}
          {failed && run.error && <div className="text-red-300">{run.error}</div>}
        </div>
      )}
    </div>
  );
}

/**
 * O trajeto de uma execução: cada coluna é uma etapa, ligada à próxima por um fio.
 * O fio acende quando a etapa seguinte está em andamento.
 */
export default function ExecutionFlow({ runs, showDetails = true }: { runs: Run[]; showDetails?: boolean }) {
  const steps = new Map<number, Run[]>();
  [...runs].sort((a, b) => a.step - b.step || a.id - b.id).forEach((r) => steps.set(r.step, [...(steps.get(r.step) ?? []), r]));
  if (steps.size === 0) return <p className="text-xs text-wtx-muted">Nenhum agente foi acionado ainda.</p>;
  return (
    <ol className="flex items-center overflow-x-auto pb-2" aria-label="Trajeto dos agentes nesta resposta">
      {[...steps.entries()].map(([step, items], i) => {
        const live = items.some((r) => r.status === "running");
        return (
          <li key={step} className="flex items-center">
            {i > 0 && (
              <span
                aria-hidden
                className={`mx-1.5 block h-px w-8 shrink-0 ${live ? "animate-trace-run bg-[linear-gradient(90deg,#2A3340_30%,#5588FF_50%,#2A3340_70%)] [background-size:300%_100%]" : "bg-wtx-border"}`}
              />
            )}
            <div className="flex flex-col gap-2">
              {items.map((r) => (
                <Node key={r.id} run={r} showDetails={showDetails} />
              ))}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
