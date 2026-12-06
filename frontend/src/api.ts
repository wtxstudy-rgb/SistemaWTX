const API_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000/api";

const REFRESH_KEY = "wtx.refresh";

// O token de acesso fica apenas em memória; só o refresh token persiste (renovação controlada).
let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;

export type User = {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  role: "admin" | "manager" | "staff" | "viewer";
  company: number | null;
  company_name: string | null;
  is_platform_admin: boolean;
};

export class ApiError extends Error {
  status: number;
  data: unknown;
  constructor(status: number, message: string, data: unknown) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

export function getRefreshToken() {
  try {
    return localStorage.getItem(REFRESH_KEY);
  } catch {
    return null;
  }
}

export function setTokens(access: string | null, refresh?: string | null) {
  accessToken = access;
  try {
    if (refresh === null) localStorage.removeItem(REFRESH_KEY);
    else if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
  } catch {
    /* armazenamento indisponível: a sessão vale apenas até recarregar */
  }
}

export function clearTokens() {
  setTokens(null, null);
}

async function tryRefresh(): Promise<boolean> {
  const refresh = getRefreshToken();
  if (!refresh) return false;
  if (!refreshing) {
    refreshing = fetch(`${API_URL}/auth/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
    })
      .then(async (res) => {
        if (!res.ok) return false;
        const data = await res.json();
        setTokens(data.access, data.refresh ?? refresh);
        return true;
      })
      .catch(() => false)
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

function messageFrom(data: unknown, fallback: string): string {
  if (data && typeof data === "object") {
    const d = data as Record<string, unknown>;
    if (typeof d.detail === "string") return d.detail;
    const first = Object.values(d)[0];
    if (Array.isArray(first) && typeof first[0] === "string") return first[0];
    if (typeof first === "string") return first;
  }
  return fallback;
}

export async function api<T = unknown>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  // Após recarregar a página só existe o refresh token: renova antes de chamar, sem passar por um 401.
  const isCredentialCall = path.startsWith("/auth/login/") || path.startsWith("/auth/register/");
  if (!accessToken && !isCredentialCall && getRefreshToken()) await tryRefresh();

  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...options, headers });
  } catch {
    throw new ApiError(0, "Não foi possível conectar ao servidor.", null);
  }

  if (res.status === 401 && retry && getRefreshToken() && (await tryRefresh())) {
    return api<T>(path, options, false);
  }

  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) throw new ApiError(res.status, messageFrom(data, "Erro inesperado."), data);
  return data as T;
}
