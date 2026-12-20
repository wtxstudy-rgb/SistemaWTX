import { MailCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";

/** Faixa no topo enquanto o e-mail não foi confirmado: explica o que está travado e permite reenviar o link. */
export default function EmailBanner() {
  const { user, refreshUser } = useAuth();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  const show = !!user && !user.email_verified && !user.is_platform_admin;

  // Quem confirma o e-mail em outra aba ou no celular vê a faixa sumir ao voltar para esta aba.
  useEffect(() => {
    if (!show) return;
    const onVisible = () => {
      if (!document.hidden) void refreshUser();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [show, refreshUser]);

  if (!show || !user) return null;

  async function resend() {
    setBusy(true);
    setMessage("");
    setFailed(false);
    try {
      const r = await api<{ detail: string }>("/auth/resend-verification/", { method: "POST" });
      setMessage(r.detail);
    } catch (e) {
      setFailed(true);
      setMessage(e instanceof ApiError ? e.message : "Não foi possível enviar agora.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div role="status" className="border-b border-wtx-warn/30 bg-wtx-warn/10 px-4 py-2 text-[13px] sm:px-6 sm:text-sm lg:px-10">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
        <div className="flex min-w-0 flex-1 basis-60 items-start gap-2">
          <MailCheck size={16} className="mt-0.5 shrink-0 text-wtx-warn" aria-hidden />
          <p className="min-w-0 leading-snug">
            <span className="font-medium">Confirme seu e-mail</span>
            <span className="hidden sm:inline"> (<span className="break-all">{user.email}</span>)</span> para liberar a IA e o convite de usuários.
            <span className="hidden sm:inline"> Enviamos um link para esse endereço.</span>
          </p>
        </div>
        <div className="flex shrink-0 gap-1.5">
          <button className="btn-secondary !px-3 !py-1 text-[13px]" onClick={() => void resend()} disabled={busy}>
            {busy ? "Enviando…" : "Reenviar e-mail"}
          </button>
          <button className="btn-ghost !px-2.5 !py-1 text-[13px]" onClick={() => void refreshUser()}>
            Já confirmei
          </button>
        </div>
      </div>
      {message && <p className={`mt-1 pl-6 text-xs ${failed ? "text-red-300" : "text-emerald-300"}`}>{message}</p>}
    </div>
  );
}
