import { Bot, MessageCircle } from "lucide-react";
import { Link } from "react-router-dom";

// WhatsApp da equipe WTX (somente dígitos, com DDI). Pode ser trocado no build com VITE_WTX_WHATSAPP.
const WTX_WHATSAPP = ((import.meta.env.VITE_WTX_WHATSAPP as string | undefined) ?? "5538984016441").replace(/\D/g, "");
const WA_TEXT = "Olá! Preciso de ajuda com o sistema WTX.";

/** Cartão "Fale com um assistente da WTX": assistente de IA do sistema e WhatsApp da equipe. */
export default function WtxHelp() {
  return (
    <section className="card flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5" aria-labelledby="wtx-help-title">
      <div className="min-w-0">
        <h2 id="wtx-help-title" className="font-semibold">Fale com um assistente da WTX</h2>
        <p className="mt-1 text-sm text-wtx-muted">Tire dúvidas sobre o sistema na hora com o assistente de IA, ou chame a nossa equipe no WhatsApp.</p>
      </div>
      <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
        <Link to="/ai-chat" className="btn-primary justify-center">
          <Bot size={16} aria-hidden /> Assistente de IA
        </Link>
        {WTX_WHATSAPP && (
          <a
            href={`https://wa.me/${WTX_WHATSAPP}?text=${encodeURIComponent(WA_TEXT)}`}
            target="_blank"
            rel="noopener noreferrer"
            className="btn-ghost justify-center border border-wtx-border"
          >
            <MessageCircle size={16} aria-hidden /> WhatsApp da equipe
          </a>
        )}
      </div>
    </section>
  );
}
