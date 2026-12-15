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
    <div role="status" className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-wtx-warn/30 bg-wtx-warn/10 px-4 py-2.5 text-sm sm:px-6 lg:px-10">
      <MailCheck size={18} className="shrink-0 text-wtx-warn" aria-hidden />
      <p className="min-w-[18rem] flex-1">
        <span className="font-medium">Confirme seu e-mail</span> ({user.email}) para liberar a IA e o convite de usuários. Enviamos um link para esse endereço.
      </p>
      {message && <span className={`text-xs ${failed ? "text-red-300" : "text-emerald-300"}`}>{message}</span>}
      <div className="flex gap-2">
        <button className="btn-secondary !px-3 !py-1.5" onClick={() => void resend()} disabled={busy}>
          {busy ? "Enviando…" : "Reenviar e-mail"}
        </button>
        <button className="btn-ghost !px-3 !py-1.5" onClick={() => void refreshUser()}>
          Já confirmei
        </button>
      </div>
    </div>
  );
}
