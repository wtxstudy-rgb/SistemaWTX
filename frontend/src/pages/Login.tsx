import { Loader2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { ApiError } from "../api";
import { useAuth } from "../auth";
import Logo from "../components/Logo";

export default function Login() {
  const { user, login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [company, setCompany] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "login") await login(email, password);
      else await register({ company_name: company, email, password });
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) setError("Muitas tentativas. Aguarde um minuto e tente novamente.");
      else if (err instanceof ApiError && err.status === 401) setError("E-mail ou senha incorretos, ou conta suspensa.");
      else setError(err instanceof Error ? err.message : "Erro inesperado.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-full items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm animate-fade-in">
        <div className="mb-8 flex justify-center">
          <Logo size={48} />
        </div>
        <form onSubmit={onSubmit} className="card space-y-4 p-6">
          <div>
            <h1 className="text-lg font-semibold">{mode === "login" ? "Entrar" : "Criar conta da empresa"}</h1>
            <p className="mt-1 text-sm text-wtx-muted">
              {mode === "login" ? "Acesse sua plataforma." : "Você será o administrador. 14 dias de teste."}
            </p>
          </div>

          {mode === "register" && (
            <label className="block space-y-1.5">
              <span className="text-xs text-wtx-muted">Nome da empresa</span>
              <input className="input" value={company} onChange={(e) => setCompany(e.target.value)} required maxLength={150} />
            </label>
          )}
          <label className="block space-y-1.5">
            <span className="text-xs text-wtx-muted">E-mail</span>
            <input className="input" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs text-wtx-muted">Senha</span>
            <input
              className="input"
              type="password"
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={mode === "register" ? 10 : undefined}
            />
            {mode === "register" && <span className="text-[11px] text-wtx-muted">Mínimo de 10 caracteres.</span>}
          </label>

          {error && (
            <div role="alert" className="rounded-lg border border-wtx-danger/40 bg-wtx-danger/10 px-3 py-2 text-sm text-red-300">
              {error}
            </div>
          )}

          <button className="btn-primary w-full" disabled={busy}>
            {busy && <Loader2 size={16} className="animate-spin" />}
            {mode === "login" ? "Entrar" : "Criar conta"}
          </button>
        </form>

        <button
          className="mt-4 w-full text-center text-sm text-wtx-muted hover:text-wtx-text"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError(null);
          }}
        >
          {mode === "login" ? "Ainda não tem conta? Cadastre sua empresa" : "Já tem conta? Entrar"}
        </button>
      </div>
    </div>
  );
}
