import { CheckCircle2, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import Logo from "../components/Logo";
import { Spinner } from "../components/ui";

type State = "loading" | "ok" | "error";

export default function ConfirmEmail() {
  const { user, loading, refreshUser } = useAuth();
  // O token vem no fragmento (#): não é enviado ao servidor HTTP nem incluído no cabeçalho Referer.
  const token = new URLSearchParams(window.location.hash.replace(/^#/, "")).get("token");
  const [state, setState] = useState<State>(token ? "loading" : "error");
  const [message, setMessage] = useState(token ? "" : "Este link está incompleto. Abra o link do e-mail de confirmação de novo.");
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return; // o modo estrito do React roda o efeito duas vezes
    started.current = true;
    api<{ detail: string }>("/auth/verify-email/", { method: "POST", body: JSON.stringify({ token }) })
      .then((r) => {
        setState("ok");
        setMessage(r.detail);
      })
      .catch((e) => {
        setState("error");
        setMessage(e instanceof ApiError ? e.message : "Não foi possível confirmar agora. Tente de novo em instantes.");
      });
  }, [token]);

  // Quem já está logado neste navegador passa a ver a conta como confirmada (e a faixa de aviso some).
  useEffect(() => {
    if (state === "ok" && !loading && user && !user.email_verified) void refreshUser();
  }, [state, loading, user, refreshUser]);

  return (
    <div className="flex min-h-full items-center justify-center px-5 py-12">
      <div className="w-full max-w-sm">
        <div className="mb-8">
          <Logo size={40} />
        </div>
        {state === "loading" && (
          <>
            <h1 className="text-2xl font-semibold">Confirmando seu e-mail…</h1>
            <div className="mt-6"><Spinner /></div>
          </>
        )}
        {state === "ok" && (
          <>
            <CheckCircle2 className="text-emerald-300" size={32} aria-hidden />
            <h1 className="mt-3 text-2xl font-semibold">E-mail confirmado</h1>
            <p role="status" className="mt-2 text-sm text-wtx-muted">{message}</p>
            <Link to="/" className="btn-primary mt-6 w-full">Ir para o painel</Link>
          </>
        )}
        {state === "error" && (
          <>
            <XCircle className="text-red-300" size={32} aria-hidden />
            <h1 className="mt-3 text-2xl font-semibold">Não foi possível confirmar</h1>
            <p role="alert" className="mt-2 text-sm text-wtx-muted">{message}</p>
            <Link to="/" className="btn-primary mt-6 w-full">Entrar e pedir novo link</Link>
          </>
        )}
      </div>
    </div>
  );
}
