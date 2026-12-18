import { Check, ChevronRight, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet, peek } from "../api";

type Step = { id: string; title: string; hint: string; path: string; done: boolean };
type Data = { steps: Step[]; done: number; total: number };

const KEY = "wtx-primeiros-passos-oculto";

function hidden() {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export default function GettingStarted() {
  const [data, setData] = useState<Data | null>(() => peek<Data>("/core/onboarding/"));
  const [off, setOff] = useState(hidden);

  useEffect(() => {
    if (off) return;
    let cancelled = false;
    apiGet<Data>("/core/onboarding/").then((d) => !cancelled && setData(d)).catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [off]);

  if (off || !data || data.total === 0 || data.done === data.total) return null;

  const hide = () => {
    try {
      localStorage.setItem(KEY, "1");
    } catch {
      /* sem armazenamento: some só nesta visita */
    }
    setOff(true);
  };

  return (
    <section className="card mb-5 p-5" aria-label="Primeiros passos">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <h2 className="text-[15px] font-semibold">Primeiros passos</h2>
          <p className="text-[13px] text-wtx-muted">{data.done} de {data.total} concluídos. Cada passo leva poucos minutos.</p>
        </div>
        <button className="btn-ghost !p-2" onClick={hide} aria-label="Ocultar primeiros passos" title="Ocultar">
          <X size={16} />
        </button>
      </div>
      <div className="mb-4 h-1.5 overflow-hidden rounded-full bg-wtx-raised" role="progressbar" aria-valuenow={data.done} aria-valuemin={0} aria-valuemax={data.total}>
        <div className="h-full origin-left bg-wtx-blue transition-transform duration-300 motion-reduce:transition-none" style={{ transform: `scaleX(${data.total ? data.done / data.total : 0})` }} />
      </div>
      <ul className="divide-y divide-wtx-border/70">
        {data.steps.map((s) => (
          <li key={s.id}>
            <Link to={s.path} className="flex items-center gap-3 py-2.5 hover:opacity-90">
              <span className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border ${s.done ? "border-transparent bg-emerald-500 text-white" : "border-wtx-border"}`}>
                {s.done && <Check size={12} />}
              </span>
              <span className="min-w-0 flex-1">
                <span className={`block text-sm ${s.done ? "text-wtx-muted line-through" : "font-medium"}`}>{s.title}</span>
                {!s.done && <span className="block text-xs text-wtx-muted">{s.hint}</span>}
              </span>
              {!s.done && <ChevronRight size={16} className="text-wtx-muted" />}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
