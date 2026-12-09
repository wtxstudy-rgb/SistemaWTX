import { Loader2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { ApiError } from "../api";
import { useAuth } from "../auth";
import Logo from "../components/Logo";

/** Execução de exemplo: mostra como a plataforma responde, com agentes que planejam, analisam e revisam. */
const STEPS: { agents: { name: string; job: string }[] }[] = [
  { agents: [{ name: "WTX Master", job: "Planeja" }] },
  { agents: [{ name: "WTX Analyst", job: "Analisa" }, { name: "WTX Strategist", job: "Propõe" }] },
  { agents: [{ name: "WTX Reviewer", job: "Revisa" }] },
  { agents: [{ name: "WTX Master", job: "Entrega" }] },
];

function Hero() {
  let delay = 350;
  return (
    <div className="relative hidden flex-1 flex-col justify-between overflow-hidden bg-wtx-surface p-12 lg:flex">
      <Logo size={40} />

      <div className="max-w-xl">
        <h2 className="text-[40px] font-semibold leading-[1.1]">Vários agentes trabalham.<br />Você recebe uma resposta revisada.</h2>
        <p className="mt-4 max-w-md text-base text-wtx-muted">
          Clientes, funil, agenda e atendimento da sua empresa num só lugar, com uma equipe de IA que sugere e você decide.
        </p>

        <ol className="mt-12 flex items-center" aria-label="Exemplo de como uma pergunta é respondida">
          {STEPS.map((step, i) => {
            const stepDelay = delay;
            delay += 650;
            return (
              <li key={i} className="flex items-center">
                {i > 0 && (
                  <span aria-hidden className="relative mx-1 block h-px w-8 bg-wtx-border">
                    <span className="absolute inset-0 origin-left scale-x-0 animate-wire-on bg-wtx-blue" style={{ animationDelay: `${stepDelay - 250}ms` }} />
                  </span>
                )}
                <div className="flex flex-col gap-2">
                  {step.agents.map((a) => (
                    <div
                      key={a.name}
                      className="animate-node-on rounded-ctl border border-wtx-border bg-wtx-raised px-3 py-2 opacity-[0.28]"
                      style={{ animationDelay: `${stepDelay}ms` }}
                    >
                      <div className="whitespace-nowrap text-[13px] font-medium">{a.name}</div>
                      <div className="text-xs text-wtx-blue-text">{a.job}</div>
                    </div>
                  ))}
                </div>
              </li>
            );
          })}
        </ol>
      </div>

      <p className="text-xs text-wtx-muted">WTX, Tecnologia &amp; Sistemas</p>
    </div>
  );
}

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
      else if (err instanceof ApiError && err.status === 0) setError("Não foi possível conectar ao servidor. Verifique sua conexão e tente de novo.");
      else setError(err instanceof Error ? err.message : "Erro inesperado.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-full">
      <Hero />
      <div className="flex w-full items-center justify-center px-5 py-10 lg:w-[480px] lg:shrink-0 lg:px-12">
        <div className="w-full max-w-sm">
          <div className="mb-10 lg:hidden">
            <Logo size={40} />
          </div>

          <h1 className="text-2xl font-semibold">{mode === "login" ? "Entrar na plataforma" : "Criar a conta da empresa"}</h1>
          <p className="mt-1.5 text-sm text-wtx-muted">
            {mode === "login" ? "Use o e-mail e a senha do seu cadastro." : "Você será o administrador. O teste gratuito dura 14 dias."}
          </p>

          <form onSubmit={onSubmit} className="mt-7 space-y-4">
            {mode === "register" && (
              <label className="block space-y-1.5">
                <span className="text-[13px] font-medium text-wtx-muted">Nome da empresa</span>
                <input className="input" value={company} onChange={(e) => setCompany(e.target.value)} required maxLength={150} autoComplete="organization" />
              </label>
            )}
            <label className="block space-y-1.5">
              <span className="text-[13px] font-medium text-wtx-muted">E-mail</span>
              <input className="input" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </label>
            <label className="block space-y-1.5">
              <span className="text-[13px] font-medium text-wtx-muted">Senha</span>
              <input
                className="input"
                type="password"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={mode === "register" ? 10 : undefined}
              />
              {mode === "register" && <span className="block text-xs text-wtx-muted">Mínimo de 10 caracteres.</span>}
            </label>

            {error && (
              <div role="alert" className="rounded-ctl border border-wtx-danger/40 bg-wtx-danger/10 px-3 py-2 text-sm text-red-200">
                {error}
              </div>
            )}

            <button className="btn-primary w-full" disabled={busy}>
              {busy && <Loader2 size={16} className="animate-spin" />}
              {mode === "login" ? "Entrar" : "Criar conta"}
            </button>
          </form>

          {mode === "login" && <Link className="mt-4 block text-sm text-wtx-muted underline-offset-4 hover:text-wtx-text hover:underline" to="/recuperar-senha">Esqueci minha senha</Link>}

          <button
            className="mt-5 text-sm text-wtx-muted underline-offset-4 hover:text-wtx-text hover:underline"
            onClick={() => {
              setMode(mode === "login" ? "register" : "login");
              setError(null);
            }}
          >
            {mode === "login" ? "Ainda não tem conta? Cadastre sua empresa" : "Já tem conta? Entrar"}
          </button>
        </div>
      </div>
    </div>
  );
}
