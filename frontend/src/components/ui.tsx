import { Loader2, X } from "lucide-react";
import { useEffect, type ReactNode } from "react";
import { ApiError } from "../api";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-wtx-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function ErrorBanner({ error }: { error: unknown }) {
  if (!error) return null;
  const message = error instanceof Error ? error.message : String(error);
  const planBlocked = error instanceof ApiError && error.status === 403;
  return (
    <div role="alert" className="mb-4 rounded-lg border border-wtx-danger/40 bg-wtx-danger/10 px-3 py-2 text-sm text-red-300">
      {planBlocked ? "Seu plano ou seu perfil não dá acesso a este recurso. " : ""}
      {message}
    </div>
  );
}

export function Spinner() {
  return (
    <div className="flex justify-center p-10 text-wtx-muted">
      <Loader2 className="animate-spin" />
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="card p-10 text-center text-sm text-wtx-muted">{children}</div>;
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className="absolute inset-0 bg-black/70" onClick={onClose} />
      <div className="card relative max-h-[92vh] w-full overflow-y-auto bg-wtx-surface p-5 shadow-2xl animate-fade-in sm:max-w-lg">
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="text-base font-semibold">{title}</h2>
          <button className="btn-ghost !p-1.5" onClick={onClose} aria-label="Fechar">
            <X size={18} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-xs text-wtx-muted">{label}</span>
      {children}
      {hint && <span className="block text-[11px] text-wtx-muted">{hint}</span>}
    </label>
  );
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "blue" | "green" | "red" | "amber" }) {
  const tones = {
    neutral: "bg-wtx-raised text-wtx-muted",
    blue: "bg-wtx-blue/15 text-blue-300",
    green: "bg-wtx-success/15 text-green-300",
    red: "bg-wtx-danger/15 text-red-300",
    amber: "bg-amber-500/15 text-amber-300",
  };
  return <span className={`inline-block rounded px-1.5 py-0.5 text-[11px] font-medium ${tones[tone]}`}>{children}</span>;
}
