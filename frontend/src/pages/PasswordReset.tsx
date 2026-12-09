import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api";
import Logo from "../components/Logo";

export default function PasswordReset() {
  // Fragmento não é enviado ao servidor HTTP nem incluído no cabeçalho Referer.
  const resetParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const uid = resetParams.get("uid");
  const token = resetParams.get("token");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      if (uid && token) {
        if (password !== confirm) throw new Error("As senhas não coincidem.");
        const result = await api<{detail: string}>("/auth/password-reset/confirm/", { method: "POST", body: JSON.stringify({ uid, token, password }) });
        setMessage(result.detail);
      } else {
        const result = await api<{detail: string}>("/auth/password-reset/", { method: "POST", body: JSON.stringify({ email }) });
        setMessage(result.detail);
      }
    } catch (err) { setError(err instanceof ApiError ? err.message : err instanceof Error ? err.message : "Não foi possível concluir."); }
    finally { setBusy(false); }
  }

  return <div className="flex min-h-full items-center justify-center px-5 py-12"><div className="w-full max-w-sm">
    <div className="mb-8"><Logo size={40} /></div>
    <h1 className="text-2xl font-semibold">{uid && token ? "Criar nova senha" : "Recuperar senha"}</h1>
    <p className="mt-2 text-sm text-wtx-muted">{uid && token ? "Escolha uma senha forte para sua conta." : "Informe seu e-mail. Se houver uma conta, enviaremos um link de uso único."}</p>
    <form onSubmit={submit} className="mt-7 space-y-4">
      {!uid || !token ? <label className="block space-y-1.5"><span className="text-sm text-wtx-muted">E-mail</span><input className="input" type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} /></label> : <>
        <label className="block space-y-1.5"><span className="text-sm text-wtx-muted">Nova senha</span><input className="input" type="password" autoComplete="new-password" minLength={10} required value={password} onChange={e => setPassword(e.target.value)} /></label>
        <label className="block space-y-1.5"><span className="text-sm text-wtx-muted">Confirmar senha</span><input className="input" type="password" autoComplete="new-password" minLength={10} required value={confirm} onChange={e => setConfirm(e.target.value)} /></label>
      </>}
      {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
      {message && <p role="status" className="text-sm text-emerald-300">{message}</p>}
      <button className="btn-primary w-full" disabled={busy}>{busy ? "Aguarde…" : uid && token ? "Redefinir senha" : "Enviar link"}</button>
    </form>
    <Link className="mt-6 inline-block text-sm text-wtx-muted underline" to="/login">Voltar ao login</Link>
  </div></div>;
}
