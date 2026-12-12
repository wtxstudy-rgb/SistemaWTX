import { useEffect, useState } from "react";

export const OR_STORAGE_KEY = "wtx-openrouter-callback";

/** Página pública para onde o OpenRouter devolve o cliente. Ela só repassa o código para a janela principal
 * (que continua logada, pois o login fica só em memória) e se fecha. Nada é enviado ao servidor daqui. */
export default function OpenRouterCallback() {
  const [msg, setMsg] = useState("Concluindo a conexão…");
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const code = q.get("code");
    const state = q.get("state");
    if (!code || !state) {
      setMsg("A conexão foi cancelada ou não foi concluída. Você pode fechar esta janela e tentar de novo.");
      return;
    }
    let sent = false;
    try {
      if (window.opener) {
        window.opener.postMessage({ type: OR_STORAGE_KEY, code, state }, window.location.origin);
        sent = true;
      }
    } catch { /* o navegador pode ter cortado o vínculo com a janela principal */ }
    try {
      localStorage.setItem(OR_STORAGE_KEY, JSON.stringify({ code, state, at: Date.now() }));
      sent = true;
    } catch { /* armazenamento bloqueado */ }
    window.history.replaceState(null, "", window.location.pathname);
    if (sent) {
      setMsg("Conectado! Pode fechar esta janela.");
      setTimeout(() => window.close(), 600);
    } else {
      setMsg("Não foi possível concluir. Feche esta janela e tente de novo.");
    }
  }, []);
  return <div className="flex h-full items-center justify-center p-6 text-center text-wtx-muted">{msg}</div>;
}
