import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, clearDataCache, clearTokens, getRefreshToken, restoreSession, setTokens, takeSessionUser, type User } from "./api";

type AuthState = {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (input: { company_name: string; email: string; password: string; accept_terms: boolean }) => Promise<void>;
  /** Entra (ou cria a conta) com o token que o botão do Google entrega. */
  loginWithGoogle: (credential: string, opts?: { companyName?: string; acceptTerms?: boolean }) => Promise<void>;
  logout: () => Promise<void>;
  /** Busca de novo os dados do usuário (ex.: depois de confirmar o e-mail em outra aba). */
  refreshUser: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

type TokenResponse = { access: string; refresh?: string; user: User };

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  // Ao abrir ou recarregar a página, recupera a sessão pelo cookie HttpOnly (o refresh nunca fica em localStorage).
  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (await restoreSession()) {
        try {
          const me = takeSessionUser() ?? (await api<User>("/auth/me/"));
          if (!cancelled) setUser(me);
        } catch {
          clearTokens();
        }
      }
      if (!cancelled) setLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const data = await api<TokenResponse>("/auth/login/", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    clearDataCache();
    setTokens(data.access, data.refresh);
    setUser(data.user);
  }, []);

  const register = useCallback(async (input: { company_name: string; email: string; password: string; accept_terms: boolean }) => {
    const data = await api<TokenResponse>("/auth/register/", { method: "POST", body: JSON.stringify(input) });
    clearDataCache();
    setTokens(data.access, data.refresh);
    setUser(data.user);
  }, []);

  const loginWithGoogle = useCallback(async (credential: string, opts: { companyName?: string; acceptTerms?: boolean } = {}) => {
    const data = await api<TokenResponse>("/auth/google/", {
      method: "POST",
      body: JSON.stringify({ credential, ...(opts.companyName ? { company_name: opts.companyName } : {}), ...(opts.acceptTerms ? { accept_terms: true } : {}) }),
    });
    clearDataCache();
    setTokens(data.access, data.refresh);
    setUser(data.user);
  }, []);

  const logout = useCallback(async () => {
    const refresh = getRefreshToken();
    try {
      await api("/auth/logout/", { method: "POST", body: JSON.stringify(refresh ? { refresh } : {}) });
    } catch {
      /* encerra a sessão local mesmo se o servidor não responder */
    }
    clearTokens();
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      setUser(await api<User>("/auth/me/"));
    } catch {
      /* mantém o que já está na tela; a próxima chamada trata sessão expirada */
    }
  }, []);

  const value = useMemo(() => ({ user, loading, login, register, loginWithGoogle, logout, refreshUser }), [user, loading, login, register, loginWithGoogle, logout, refreshUser]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth deve ser usado dentro de AuthProvider.");
  return ctx;
}
