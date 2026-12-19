import { Loader2, TriangleAlert, X, type LucideIcon } from "lucide-react";
import { useEffect, type ReactNode } from "react";
import { ApiError } from "../api";

export function PageHeader({ title, subtitle, actions, compact }: { title: string; subtitle?: string; actions?: ReactNode; compact?: boolean }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-3 sm:mb-7">
      <div className="min-w-0">
        <h1 className="text-[22px] font-semibold leading-tight sm:text-[28px]">{title}</h1>
        {subtitle && <p className={`mt-1.5 max-w-2xl text-sm text-wtx-muted ${compact ? "hidden sm:block" : ""}`}>{subtitle}</p>}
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
    <div role="alert" className="mb-4 flex items-start gap-2.5 rounded-ctl border border-wtx-danger/40 bg-wtx-danger/10 px-3.5 py-2.5 text-sm text-red-200">
      <TriangleAlert size={16} className="mt-0.5 shrink-0 text-wtx-danger" aria-hidden />
      <span>
        {planBlocked ? "Seu plano ou seu perfil não dá acesso a este recurso. " : ""}
        {message}
      </span>
    </div>
  );
}

export function Spinner() {
  return (
    <div className="flex justify-center p-10 text-wtx-muted" role="status" aria-label="Carregando">
      <Loader2 className="animate-spin" />
    </div>
  );
}

/** Estado vazio: diz o que falta e, quando há, oferece a ação seguinte. */
export function Empty({ children, icon: Icon, action }: { children: ReactNode; icon?: LucideIcon; action?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center gap-3 px-6 py-10 text-center text-sm text-wtx-muted">
      {Icon && <Icon size={22} className="text-wtx-blue-text" aria-hidden />}
      <div className="max-w-md">{children}</div>
      {action}
    </div>
  );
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
      <div className="relative max-h-[92dvh] w-full animate-fade-in overflow-y-auto rounded-t-float border border-wtx-border bg-wtx-surface p-5 shadow-2xl sm:max-w-lg sm:rounded-float">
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
      <span className="text-[13px] font-medium text-wtx-muted">{label}</span>
      {children}
      {hint && <span className="block text-xs text-wtx-muted">{hint}</span>}
    </label>
  );
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "blue" | "green" | "red" | "amber" }) {
  const tones = {
    neutral: "bg-wtx-raised text-wtx-muted",
    blue: "bg-wtx-blue/15 text-wtx-blue-text",
    green: "bg-wtx-success/15 text-green-300",
    red: "bg-wtx-danger/15 text-red-300",
    amber: "bg-wtx-warn/15 text-amber-300",
  };
  return <span className={`inline-block rounded-md px-2 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>;
}
