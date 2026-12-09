import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, clearTokens, getRefreshToken, setTokens, type User } from "./api";

type AuthState = {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (input: { company_name: string; email: string; password: string }) => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

type TokenResponse = { access: string; refresh: string; user: User };

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  // Restaura a sessão somente enquanto os tokens em memória ainda existirem (não persiste refresh no navegador).
  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (getRefreshToken()) {
        try {
          const me = await api<User>("/auth/me/");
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
    setTokens(data.access, data.refresh);
    setUser(data.user);
  }, []);

  const register = useCallback(async (input: { company_name: string; email: string; password: string }) => {
    const data = await api<TokenResponse>("/auth/register/", { method: "POST", body: JSON.stringify(input) });
    setTokens(data.access, data.refresh);
    setUser(data.user);
  }, []);

  const logout = useCallback(async () => {
    const refresh = getRefreshToken();
    try {
      if (refresh) await api("/auth/logout/", { method: "POST", body: JSON.stringify({ refresh }) });
    } catch {
      /* encerra a sessão local mesmo se o servidor não responder */
    }
    clearTokens();
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, loading, login, register, logout }), [user, loading, login, register, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth deve ser usado dentro de AuthProvider.");
  return ctx;
}
