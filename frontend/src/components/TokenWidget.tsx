import { Coins } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";

export type Wallet = {
  balance: number; plan_balance: number; pack_balance: number; cycle_allotment: number; used_percent: number;
  cycle_end: string | null; level: "ok" | "warning" | "exhausted"; estimated_replies: number; can_buy: boolean;
};

export const fmt = (n: number) => n.toLocaleString("pt-BR");

/** Saldo de tokens de IA da empresa, sempre visível no menu. Muda de cor perto do limite. */
export default function TokenWidget() {
  const [w, setW] = useState<Wallet | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () => api<Wallet>("/billing/tokens/wallet/").then((d) => alive && setW(d)).catch(() => undefined);
    void load();
    // Só consulta com a aba visível: abas esquecidas em segundo plano não pesam no servidor gratuito.
    const t = window.setInterval(() => { if (!document.hidden) void load(); }, 60_000);
    const onVisible = () => { if (!document.hidden) void load(); };
    document.addEventListener("visibilitychange", onVisible);
    return () => { alive = false; window.clearInterval(t); document.removeEventListener("visibilitychange", onVisible); };
  }, []);
  if (!w || (w.cycle_allotment === 0 && w.balance === 0 && w.level !== "exhausted")) return null;
  const bar = w.level === "exhausted" ? "bg-wtx-danger" : w.level === "warning" ? "bg-wtx-warn" : "bg-wtx-blue";
  const left = Math.max(0, 100 - w.used_percent);
  return (
    <Link to="/planos" className="mx-3 mb-3 block rounded-ctl border border-wtx-border bg-wtx-raised/60 p-3 transition hover:border-wtx-blue/60" aria-label="Tokens de IA. Abrir planos e pacotes">
      <div className="flex items-center gap-2 text-xs text-wtx-muted"><Coins size={14} aria-hidden />Tokens de IA</div>
      <div className="mt-1 text-lg font-semibold leading-none">{fmt(w.balance)}</div>
      <div className="mt-2 h-1.5 overflow-hidden rounded bg-wtx-border" role="progressbar" aria-valuenow={left} aria-valuemin={0} aria-valuemax={100}>
        <div className={`h-full ${bar}`} style={{ width: `${left}%` }} />
      </div>
      <div className="mt-1.5 text-[11px] text-wtx-muted">
        {w.level === "exhausted" ? "Tokens esgotados. Toque para ver pacotes." : w.level === "warning" ? `Restam ${left}% da franquia do ciclo.` : `≈ ${fmt(w.estimated_replies)} respostas restantes`}
      </div>
    </Link>
  );
}
