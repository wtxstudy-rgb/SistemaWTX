import { useEffect, useRef, useState } from "react";
import { api } from "../api";

type Credential = { credential?: string };
type GoogleId = {
  initialize: (config: { client_id: string; callback: (r: Credential) => void; ux_mode?: "popup"; auto_select?: boolean }) => void;
  renderButton: (el: HTMLElement, options: Record<string, unknown>) => void;
};
declare global {
  interface Window {
    google?: { accounts: { id: GoogleId } };
  }
}

const GSI_SRC = "https://accounts.google.com/gsi/client";
let gsi: Promise<void> | null = null;
let clientId: Promise<string | null> | null = null;

/** Carrega o script oficial do Google uma única vez (e só quando o login com Google está configurado). */
function loadGsi(): Promise<void> {
  if (window.google?.accounts?.id) return Promise.resolve();
  gsi ??= new Promise<void>((resolve, reject) => {
    const s = document.createElement("script");
    s.src = GSI_SRC;
    s.async = true;
    s.onload = () => resolve();
    s.onerror = () => {
      gsi = null; // permite tentar de novo depois (ex.: bloqueador de anúncios desligado)
      reject(new Error("gsi"));
    };
    document.head.appendChild(s);
  });
  return gsi;
}

function loadClientId(): Promise<string | null> {
  clientId ??= api<{ client_id: string | null }>("/auth/google/config/")
    .then((r) => r.client_id)
    .catch(() => {
      clientId = null;
      return null;
    });
  return clientId;
}

type Props = {
  mode: "login" | "register";
  /** Chamado com o token do Google; quem chama faz o login e devolve erro como exceção. */
  onCredential: (credential: string) => void;
  /** Substitui o botão desativado "Em breve" enquanto o recurso não está configurado. */
  fallback: React.ReactNode;
};

/** Botão oficial "Entrar com Google". Se o recurso não estiver ligado no servidor, mostra o `fallback`. */
export default function GoogleSignIn({ mode, onCredential, fallback }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const onCredentialRef = useRef(onCredential);
  onCredentialRef.current = onCredential;
  const [state, setState] = useState<"loading" | "ready" | "off">("loading");
  const [id, setId] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      const cid = await loadClientId();
      if (!cid) return alive && setState("off");
      try {
        await loadGsi();
      } catch {
        return alive && setState("off");
      }
      if (!alive || !window.google) return;
      window.google.accounts.id.initialize({
        client_id: cid,
        ux_mode: "popup",
        callback: (r) => r.credential && onCredentialRef.current(r.credential),
      });
      setId(cid);
      setState("ready");
    })();
    return () => {
      alive = false;
    };
  }, []);

  // Desenha (ou redesenha, ao trocar entre "Entrar" e "Criar conta") o botão do Google dentro da caixa.
  useEffect(() => {
    if (state !== "ready" || !id || !box.current || !window.google) return;
    const width = Math.min(400, Math.max(200, Math.round(box.current.offsetWidth) || 320));
    box.current.innerHTML = "";
    window.google.accounts.id.renderButton(box.current, {
      type: "standard",
      theme: "filled_black",
      size: "large",
      shape: "pill",
      text: mode === "login" ? "signin_with" : "signup_with",
      logo_alignment: "left",
      locale: "pt-BR",
      width,
    });
  }, [state, id, mode]);

  if (state === "off") return <>{fallback}</>;
  return <div ref={box} className="flex min-h-10 w-full justify-center" aria-busy={state === "loading"} />;
}
