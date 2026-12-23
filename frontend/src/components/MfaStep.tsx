import { Loader2, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ApiError } from "../api";

/** Segundo passo do login: código de 6 dígitos do aplicativo autenticador ou um código de recuperação. */
export default function MfaStep({ onSubmit, onCancel }: { onSubmit: (code: string) => Promise<void>; onCancel: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await onSubmit(code.trim());
    } catch (err) {
      if (err instanceof ApiError && err.status === 401 && /expirou/i.test(err.message)) {
        onCancel(); // o passo venceu (5 min) ou a senha mudou: volta para o início
        return;
      }
      setError(err instanceof Error ? err.message : "Não foi possível confirmar o código.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4 text-center">
      <ShieldCheck size={44} className="mx-auto text-[#3d8bff]" aria-hidden />
      <h1 className="text-[24px] font-semibold leading-tight">Verificação em duas etapas</h1>
      <p className="text-sm text-wtx-muted">Digite o código de 6 dígitos do seu aplicativo autenticador. Sem o celular, use um código de recuperação.</p>
      <input
        className="w-full rounded-full border border-[#2a3a5c] bg-[#0b1220]/80 px-5 py-3 text-center text-xl tracking-[0.3em] text-wtx-text outline-none transition focus:border-wtx-blue focus:shadow-[0_0_0_3px_rgba(47,107,255,0.25)]"
        inputMode="text"
        autoComplete="one-time-code"
        autoFocus
        aria-label="Código de verificação"
        placeholder="000000"
        value={code}
        onChange={(e) => setCode(e.target.value)}
        required
        maxLength={20}
      />
      {error && (
        <div role="alert" className="rounded-2xl border border-wtx-danger/40 bg-wtx-danger/10 px-4 py-3 text-sm text-red-200">
          {error}
        </div>
      )}
      <button className="flex w-full items-center justify-center gap-2 rounded-full bg-gradient-to-b from-[#3d8bff] to-[#1f5fff] py-3 text-lg font-semibold text-white transition hover:brightness-110 disabled:opacity-60" disabled={busy || !code.trim()}>
        {busy && <Loader2 size={20} className="animate-spin" />} Confirmar
      </button>
      <button type="button" onClick={onCancel} className="text-sm text-wtx-muted underline-offset-4 hover:text-wtx-text hover:underline">
        Voltar
      </button>
    </form>
  );
}
