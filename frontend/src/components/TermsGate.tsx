import { Loader2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";

/**
 * Pede o aceite dos Termos e da Política às contas que ainda não aceitaram a versão vigente (contas antigas ou texto novo).
 * Fica na frente de tudo até a pessoa aceitar ou sair; o superadmin da plataforma não passa por isso.
 */
export default function TermsGate() {
  const { user, refreshUser, logout } = useAuth();
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!user || user.is_platform_admin || user.terms_accepted) return null;

  async function accept() {
    setBusy(true);
    setError("");
    try {
      await api("/auth/accept-terms/", { method: "POST", body: JSON.stringify({ accept: true }) });
      await refreshUser();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível registrar o aceite. Tente de novo.");
      setBusy(false);
    }
  }

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="terms-title" className="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 p-4">
      <div className="w-full max-w-md rounded-2xl border border-wtx-border bg-wtx-surface p-6 shadow-xl">
        <h2 id="terms-title" className="text-lg font-semibold">Termos de Uso e Política de Privacidade</h2>
        <p className="mt-2 text-sm text-wtx-muted">
          Para continuar usando o sistema, leia e aceite a versão atual dos nossos documentos.
        </p>
        <ul className="mt-3 space-y-1 text-sm">
          <li><Link to="/termos" target="_blank" className="text-wtx-blue-text hover:underline">Ler os Termos de Uso</Link></li>
          <li><Link to="/privacidade" target="_blank" className="text-wtx-blue-text hover:underline">Ler a Política de Privacidade</Link></li>
        </ul>
        <label className="mt-4 flex items-start gap-3 text-sm">
          <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0 accent-[#3d8bff]" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
          <span>Li e aceito os Termos de Uso e a Política de Privacidade.</span>
        </label>
        {error && <p role="alert" className="mt-3 text-sm text-red-300">{error}</p>}
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <button type="button" className="text-sm text-wtx-muted hover:text-wtx-text" onClick={() => void logout()}>Sair</button>
          <button type="button" className="btn-primary" disabled={!checked || busy} onClick={() => void accept()}>
            {busy ? <Loader2 size={16} className="animate-spin" /> : null} Aceitar e continuar
          </button>
        </div>
      </div>
    </div>
  );
}
