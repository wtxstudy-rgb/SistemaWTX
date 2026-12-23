import { Copy, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { Badge, Field, Modal } from "./ui";

type Flow = null | "setup" | "disable" | "codes";

/** Segurança da conta: liga/desliga a verificação em duas etapas (aplicativo autenticador) e gera códigos de recuperação. */
export default function TwoFactorCard() {
  const { user, refreshUser } = useAuth();
  const enabled = !!user?.mfa_enabled;
  const [flow, setFlow] = useState<Flow>(null);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [secret, setSecret] = useState<{ secret: string; uri: string } | null>(null);
  const [recovery, setRecovery] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function close() {
    setFlow(null); setPassword(""); setCode(""); setSecret(null); setRecovery(null); setError(null);
  }

  async function run(fn: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : "Não foi possível concluir.");
    } finally {
      setBusy(false);
    }
  }

  const startSetup = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const r = await api<{ secret: string; otpauth_uri: string }>("/auth/mfa/setup/", { method: "POST", body: JSON.stringify({ password }) });
      setSecret({ secret: r.secret, uri: r.otpauth_uri });
      setPassword("");
    });
  };
  const confirmEnable = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const r = await api<{ recovery_codes: string[] }>("/auth/mfa/enable/", { method: "POST", body: JSON.stringify({ code }) });
      setRecovery(r.recovery_codes);
      setCode("");
      await refreshUser();
    });
  };
  const disable = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      await api("/auth/mfa/disable/", { method: "POST", body: JSON.stringify({ password, code }) });
      await refreshUser();
      close();
    });
  };
  const newCodes = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const r = await api<{ recovery_codes: string[] }>("/auth/mfa/recovery-codes/", { method: "POST", body: JSON.stringify({ password, code }) });
      setRecovery(r.recovery_codes);
      setPassword(""); setCode("");
    });
  };

  const copy = (text: string) => void navigator.clipboard?.writeText(text).catch(() => undefined);
  const input = "input w-full";
  const errorBox = error && <div role="alert" className="rounded-lg border border-wtx-danger/40 bg-wtx-danger/10 px-3 py-2 text-sm text-red-300">{error}</div>;

  const codesView = recovery && (
    <div className="space-y-3">
      <p className="text-sm">Guarde estes códigos em um lugar seguro. Cada um vale <strong>uma vez</strong> e só aparecem agora.</p>
      <ul className="grid grid-cols-2 gap-2 rounded-lg bg-wtx-raised p-3 font-mono text-sm">{recovery.map((c) => <li key={c}>{c}</li>)}</ul>
      <div className="flex gap-2">
        <button type="button" className="btn-ghost" onClick={() => copy(recovery.join("\n"))}><Copy size={16} /> Copiar</button>
        <button type="button" className="btn-primary ml-auto" onClick={close}>Guardei os códigos</button>
      </div>
    </div>
  );

  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 text-sm font-semibold"><ShieldCheck size={18} aria-hidden /> Verificação em duas etapas {enabled ? <Badge tone="green">Ligada</Badge> : <Badge>Desligada</Badge>}</div>
          <p className="mt-1 text-sm text-wtx-muted">Além da senha, o login pede um código do aplicativo autenticador (Google Authenticator, Microsoft Authenticator, Authy…).</p>
        </div>
        <div className="flex gap-2">
          {enabled ? (
            <>
              <button className="btn-ghost" onClick={() => setFlow("codes")}>Novos códigos de recuperação</button>
              <button className="btn-ghost" onClick={() => setFlow("disable")}>Desligar</button>
            </>
          ) : (
            <button className="btn-primary" onClick={() => setFlow("setup")}>Ligar</button>
          )}
        </div>
      </div>

      {flow === "setup" && (
        <Modal title="Ligar verificação em duas etapas" onClose={close}>
          {recovery ? codesView : !secret ? (
            <form onSubmit={startSetup} className="space-y-3">
              <p className="text-sm text-wtx-muted">Confirme sua senha para começar.</p>
              <Field label="Senha atual"><input className={input} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required autoFocus /></Field>
              {errorBox}
              <button className="btn-primary w-full" disabled={busy}>Continuar</button>
            </form>
          ) : (
            <form onSubmit={confirmEnable} className="space-y-3">
              <p className="text-sm">1. No aplicativo autenticador, adicione uma conta digitando esta chave (ou <a className="text-wtx-blue-text underline" href={secret.uri}>abra direto no celular</a>):</p>
              <div className="flex items-center gap-2 rounded-lg bg-wtx-raised p-3 font-mono text-sm"><span className="min-w-0 flex-1 break-all">{secret.secret}</span><button type="button" className="btn-ghost !p-1.5" onClick={() => copy(secret.secret)} aria-label="Copiar chave"><Copy size={16} /></button></div>
              <p className="text-sm">2. Digite o código de 6 dígitos que o aplicativo mostrar:</p>
              <input className={input} inputMode="numeric" autoComplete="one-time-code" placeholder="000000" value={code} onChange={(e) => setCode(e.target.value)} required maxLength={10} autoFocus aria-label="Código de 6 dígitos" />
              {errorBox}
              <button className="btn-primary w-full" disabled={busy || !code.trim()}>Ligar</button>
            </form>
          )}
        </Modal>
      )}

      {flow === "disable" && (
        <Modal title="Desligar verificação em duas etapas" onClose={close}>
          <form onSubmit={disable} className="space-y-3">
            <Field label="Senha atual"><input className={input} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required autoFocus /></Field>
            <Field label="Código do aplicativo ou de recuperação"><input className={input} autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} required maxLength={20} /></Field>
            {errorBox}
            <button className="btn-primary w-full" disabled={busy}>Desligar</button>
          </form>
        </Modal>
      )}

      {flow === "codes" && (
        <Modal title="Novos códigos de recuperação" onClose={close}>
          {recovery ? codesView : (
            <form onSubmit={newCodes} className="space-y-3">
              <p className="text-sm text-wtx-muted">Os códigos antigos deixam de valer.</p>
              <Field label="Senha atual"><input className={input} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required autoFocus /></Field>
              <Field label="Código do aplicativo ou de recuperação"><input className={input} autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} required maxLength={20} /></Field>
              {errorBox}
              <button className="btn-primary w-full" disabled={busy}>Gerar novos códigos</button>
            </form>
          )}
        </Modal>
      )}
    </section>
  );
}
