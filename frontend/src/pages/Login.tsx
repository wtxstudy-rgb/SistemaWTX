import { ArrowRight, Loader2, Lock, Mail } from "lucide-react";
import { useCallback, useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { ApiError } from "../api";
import { useAuth } from "../auth";
import GoogleSignIn from "../components/GoogleSignIn";
import MfaStep from "../components/MfaStep";

function GoogleMark() {
  return (
    <svg width="22" height="22" viewBox="0 0 48 48" aria-hidden>
      <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.9 6.1C12.4 13.6 17.7 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.1 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.4c-.5 2.9-2.1 5.3-4.5 7l7.3 5.7c4.3-4 6.9-9.8 6.9-17.2z" />
      <path fill="#FBBC05" d="M10.5 28.7a14.5 14.5 0 0 1 0-9.4l-7.9-6.1a24 24 0 0 0 0 21.6l7.9-6.1z" />
      <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.3-5.7c-2 1.4-4.7 2.3-8.6 2.3-6.3 0-11.6-4.1-13.5-9.8l-7.9 6.1C6.5 42.6 14.6 48 24 48z" />
    </svg>
  );
}

function AppleMark() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M16.4 12.6c0-2.3 1.9-3.4 2-3.5-1.1-1.6-2.8-1.8-3.4-1.8-1.4-.1-2.8.9-3.5.9s-1.8-.8-3-.8c-1.5 0-3 .9-3.8 2.3-1.6 2.8-.4 7 1.2 9.3.8 1.1 1.7 2.4 2.9 2.3 1.2 0 1.6-.7 3-.7s1.800.7 3 .7c1.300 0 2.100-1.100 2.800-2.200.9-1.300 1.300-2.500 1.300-2.600-.1 0-2.500-1-2.500-3.900zM14.200 5.700c.6-.8 1.100-1.900.9-3-.9 0-2.100.6-2.700 1.400-.6.700-1.100 1.800-1 2.900 1.100.1 2.200-.5 2.800-1.300z" />
    </svg>
  );
}

/** Foto de fundo da identidade WTX com um véu escuro para o formulário continuar legível. */
function Backdrop() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden bg-[#05070c]">
      <div className="absolute inset-0 bg-cover bg-[position:75%_center] bg-no-repeat" style={{ backgroundImage: "url(/login-bg.jpg)" }} />
      <div className="absolute inset-0 bg-gradient-to-b from-[#05070c]/55 via-[#05070c]/35 to-[#05070c]/70" />
    </div>
  );
}

export default function Login() {
  const { user, login, register, loginWithGoogle, completeMfa } = useAuth();
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [company, setCompany] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Token entregue pelo botão do Google. No modo "criar conta", o nome da empresa digitado (se houver) vira o da nova empresa.
  const onGoogle = useCallback(
    async (credential: string) => {
      setError(null);
      if (mode === "register" && !accepted) {
        setError("Para criar a conta, marque que você aceita os Termos de Uso e a Política de Privacidade.");
        return;
      }
      setBusy(true);
      try {
        const pending = await loginWithGoogle(credential, mode === "register" ? { companyName: company.trim(), acceptTerms: true } : {});
        if (pending) setMfaToken(pending.mfaToken);
      } catch (err) {
        if (err instanceof ApiError && err.status === 429) setError("Muitas tentativas. Aguarde um minuto e tente novamente.");
        else if (err instanceof ApiError && err.status === 0) setError("Não foi possível conectar ao servidor. Verifique sua conexão e tente de novo.");
        else setError(err instanceof Error ? err.message : "Não foi possível entrar com o Google.");
      } finally {
        setBusy(false);
      }
    },
    [loginWithGoogle, mode, company, accepted],
  );

  if (user) return <Navigate to="/" replace />;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "login") {
        const pending = await login(email, password);
        if (pending) setMfaToken(pending.mfaToken);
      }
      else await register({ company_name: company, email, password, accept_terms: accepted });
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        const locked = (err.data as { code?: string } | null)?.code === "account_locked";
        setError(locked ? err.message : "Muitas tentativas. Aguarde um minuto e tente novamente.");
      } else if (err instanceof ApiError && err.status === 401) setError("E-mail ou senha incorretos, ou conta suspensa.");
      else if (err instanceof ApiError && err.status === 0) setError("Não foi possível conectar ao servidor. Verifique sua conexão e tente de novo.");
      else setError(err instanceof Error ? err.message : "Erro inesperado.");
    } finally {
      setBusy(false);
    }
  }

  if (mfaToken) {
    return (
      <div className="fixed inset-0 flex items-center justify-center overflow-hidden px-5">
        <Backdrop />
        <div className="relative w-full max-w-sm">
          <MfaStep
            onSubmit={(code) => completeMfa(mfaToken, code)}
            onCancel={() => { setMfaToken(null); setPassword(""); setError(null); }}
          />
        </div>
      </div>
    );
  }

  const pill = "w-full rounded-full border border-[#2a3a5c] bg-[#0b1220]/80 px-5 py-3 text-base text-wtx-text placeholder:text-wtx-muted outline-none transition focus:border-wtx-blue focus:shadow-[0_0_0_3px_rgba(47,107,255,0.25)]";

  return (
    <div className="fixed inset-0 flex items-center justify-center overflow-hidden px-5">
      <Backdrop />
      <div className="relative w-full max-w-sm">
        <div className="flex flex-col items-center text-center">
          <img src="/logo.webp" alt="WTX" width={72} height={72} draggable={false} className="select-none [@media(max-height:720px)]:h-14 [@media(max-height:720px)]:w-14" />
          <div className="mt-1 text-[30px] font-semibold leading-none tracking-tight"><span className="font-bold">WTX</span> <span className="font-light">Intelligence</span></div>
          <div className="mt-2 text-[12px] uppercase tracking-[0.42em] [@media(max-height:720px)]:hidden text-wtx-muted">Beyond Technology</div>
        </div>

        <h1 className="mt-6 text-center text-[26px] [@media(max-height:720px)]:mt-3 font-semibold leading-tight">
          {mode === "login" ? <>Entrar na <span className="text-[#3d8bff]">plataforma</span></> : <>Criar a conta da <span className="text-[#3d8bff]">empresa</span></>}
        </h1>
        <p className="mt-1.5 text-center text-sm text-wtx-muted [@media(max-height:720px)]:hidden">
          {mode === "login" ? "Use seu e-mail para acessar sua conta de forma rápida e segura." : "Você será o administrador. O teste gratuito dura 14 dias."}
        </p>

        <form onSubmit={onSubmit} className="mt-5 space-y-3">
          {mode === "register" && (
            <input className={pill} placeholder="Nome da empresa" aria-label="Nome da empresa" value={company} onChange={(e) => setCompany(e.target.value)} required maxLength={150} autoComplete="organization" />
          )}
          <div className="relative">
            <Mail size={20} aria-hidden className="pointer-events-none absolute left-5 top-1/2 -translate-y-1/2 text-wtx-muted" />
            <input className={`${pill} pl-14`} type="email" placeholder="E-mail" aria-label="E-mail" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <div className="relative">
            <Lock size={20} aria-hidden className="pointer-events-none absolute left-5 top-1/2 -translate-y-1/2 text-wtx-muted" />
            <input
              className={`${pill} pl-14`}
              type="password"
              placeholder={mode === "register" ? "Senha (mínimo de 10 caracteres)" : "Senha"}
              aria-label="Senha"
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={mode === "register" ? 10 : undefined}
            />
          </div>

          {error && (
            <div role="alert" className="rounded-2xl border border-wtx-danger/40 bg-wtx-danger/10 px-4 py-3 text-sm text-red-200">
              {error}
            </div>
          )}

          {mode === "register" && (
            <label className="flex items-start gap-3 px-1 text-sm text-wtx-muted">
              <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0 accent-[#3d8bff]" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} required />
              <span>
                Li e aceito os <Link to="/termos" target="_blank" className="text-wtx-blue-text underline-offset-2 hover:underline">Termos de Uso</Link> e a{" "}
                <Link to="/privacidade" target="_blank" className="text-wtx-blue-text underline-offset-2 hover:underline">Política de Privacidade</Link>.
              </span>
            </label>
          )}

          <button
            className="flex w-full items-center justify-center gap-2 rounded-full bg-gradient-to-b from-[#3d8bff] to-[#1f5fff] py-3 text-lg font-semibold text-white shadow-[0_0_28px_rgba(47,107,255,0.55)] transition hover:brightness-110 disabled:opacity-60"
            disabled={busy}
          >
            {busy ? <Loader2 size={20} className="animate-spin" /> : null}
            {mode === "login" ? "Entrar" : "Criar conta"}
            {!busy && <ArrowRight size={20} aria-hidden />}
          </button>
        </form>

        {mode === "login" && (
          <Link className="mt-3 block text-center text-sm text-wtx-muted underline-offset-4 hover:text-wtx-text hover:underline" to="/recuperar-senha">
            Esqueci minha senha
          </Link>
        )}

        <div className="my-4 [@media(max-height:720px)]:my-3 flex items-center gap-4 text-sm text-wtx-muted" aria-hidden>
          <span className="h-px flex-1 bg-[#26324a]" />ou<span className="h-px flex-1 bg-[#26324a]" />
        </div>

        <div className="space-y-2.5 [@media(max-height:720px)]:space-y-2">
          <GoogleSignIn
            mode={mode}
            onCredential={(c) => void onGoogle(c)}
            fallback={
              <button type="button" disabled title="Em breve" className="flex w-full cursor-not-allowed items-center justify-center gap-3 rounded-full border border-[#2a3a5c] bg-[#0b1220]/70 px-3 py-2.5 text-[15px] opacity-60">
                <GoogleMark />
                <span>Entrar com <span className="font-semibold">Google</span></span>
              </button>
            }
          />
          <button type="button" disabled title="Em breve" className="flex w-full cursor-not-allowed items-center justify-center gap-3 rounded-full border border-[#2a3a5c] bg-[#0b1220]/70 px-3 py-2.5 text-[15px] opacity-60">
            <AppleMark />
            <span>Entrar com <span className="font-semibold">Apple</span></span>
          </button>
        </div>

        <button
          className="mt-4 block w-full text-center text-sm text-wtx-muted underline-offset-4 hover:text-wtx-text hover:underline"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError(null);
          }}
        >
          {mode === "login" ? "Ainda não tem conta? Cadastre sua empresa" : "Já tem conta? Entrar"}
        </button>

        {mode === "login" && (
          <p className="mt-4 text-center text-xs leading-relaxed [@media(max-height:720px)]:hidden text-wtx-muted">
          Ao continuar, você concorda com os nossos <Link to="/termos" className="text-wtx-blue-text hover:underline">Termos de Uso</Link> e <Link to="/privacidade" className="text-wtx-blue-text hover:underline">Política de Privacidade</Link>.
        </p>
        )}
      </div>
    </div>
  );
}
