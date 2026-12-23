const API_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000/api";

// O access token fica só em memória. O refresh token também fica em memória e, em paralelo, o servidor guarda uma cópia em
// cookie HttpOnly (que o JavaScript não lê): é ela que restaura a sessão quando a página é recarregada (F5).
let refreshToken: string | null = null;
let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;
// Usuário devolvido pela própria renovação da sessão: evita uma segunda chamada (/auth/me/) ao recarregar a página.
let sessionUser: User | null = null;

export type User = {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  role: "admin" | "manager" | "staff" | "viewer";
  company: number | null;
  company_name: string | null;
  is_platform_admin: boolean;
  email_verified: boolean;
  terms_accepted: boolean;
  mfa_enabled?: boolean;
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
  return refreshToken;
}

// Só um aviso de que já houve login neste navegador (nenhum token): evita chamar a API à toa para quem nunca entrou.
const HINT_KEY = "wtx-sessao";
export function hasSessionHint(): boolean {
  try {
    return localStorage.getItem(HINT_KEY) === "1";
  } catch {
    return false;
  }
}
function setSessionHint(on: boolean) {
  try {
    if (on) localStorage.setItem(HINT_KEY, "1");
    else localStorage.removeItem(HINT_KEY);
  } catch {
    /* sem armazenamento: a sessão só vale até recarregar, como antes */
  }
}

/** Cabeçalho e credenciais que ativam a sessão por cookie HttpOnly nas rotas de autenticação. */
const SESSION_HEADER = { "X-WTX-Session": "cookie" };
// Rotas que gravam/usam o cookie de sessão. `/auth/google/` entra só ela mesma, não `/auth/google/config/`.
const isSessionCall = (path: string) => /^\/auth\/(?:(?:login|register|refresh|logout)\/|google\/$)/.test(path);

export function setTokens(access: string | null, refresh?: string | null) {
  accessToken = access;
  if (refresh === null) refreshToken = null;
  else if (refresh) refreshToken = refresh;
  if (access) setSessionHint(true);
}

export function clearTokens() {
  accessToken = null;
  refreshToken = null;
  setSessionHint(false);
  clearDataCache(); // dados de um usuário nunca podem aparecer para o próximo
}

// Cache de leituras (stale-while-revalidate): a tela mostra de imediato o que já viu e atualiza em segundo plano.
// Fica só em memória (some ao recarregar a página e ao sair da conta) e guarda no máximo 60 respostas.
const dataCache = new Map<string, unknown>();
const DATA_CACHE_MAX = 60;

/** Última resposta guardada para este GET, ou null se ainda não houver. */
export function peek<T>(path: string): T | null {
  return dataCache.has(path) ? (dataCache.get(path) as T) : null;
}

export function clearDataCache() {
  dataCache.clear();
}

/** GET que busca dados novos e guarda o resultado para a próxima visita. */
export async function apiGet<T>(path: string): Promise<T> {
  const data = await api<T>(path);
  dataCache.delete(path);
  dataCache.set(path, data);
  if (dataCache.size > DATA_CACHE_MAX) dataCache.delete(dataCache.keys().next().value as string);
  return data;
}

/** Renova o access token com o refresh em memória ou, se não houver (página recarregada), com o cookie HttpOnly. */
async function tryRefresh(): Promise<boolean> {
  if (!getRefreshToken() && !hasSessionHint()) return false;
  if (!refreshing) {
    const refresh = getRefreshToken();
    refreshing = fetch(`${API_URL}/auth/refresh/`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json", ...SESSION_HEADER },
      body: JSON.stringify(refresh ? { refresh } : {}),
    })
      .then(async (res) => {
        if (!res.ok) {
          if (res.status === 401) clearTokens();
          return false;
        }
        const data = await res.json();
        setTokens(data.access, data.refresh ?? refresh);
        if (data.user) sessionUser = data.user as User;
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
  // Renova com o refresh token mantido apenas em memória durante a sessão atual.
  const isCredentialCall = path.startsWith("/auth/login/") || path.startsWith("/auth/register/") || path === "/auth/google/";
  if (!accessToken && !isCredentialCall && (getRefreshToken() || hasSessionHint())) await tryRefresh();

  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  const sessionCall = isSessionCall(path);
  if (sessionCall) Object.entries(SESSION_HEADER).forEach(([k, v]) => headers.set(k, v));

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...options, headers, ...(sessionCall ? { credentials: "include" as const } : {}) });
  } catch {
    throw new ApiError(0, "Não foi possível conectar ao servidor.", null);
  }

  if (res.status === 401 && retry && !sessionCall && (getRefreshToken() || hasSessionHint()) && (await tryRefresh())) {
    return api<T>(path, options, false);
  }

  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) throw new ApiError(res.status, messageFrom(data, "Erro inesperado."), data);
  return data as T;
}

/** Baixa um arquivo (planilha, CSV) com a sessão atual. */
export async function apiBlob(path: string, retry = true): Promise<Blob> {
  if (!accessToken && (getRefreshToken() || hasSessionHint())) await tryRefresh();
  const headers = new Headers();
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { headers });
  } catch {
    throw new ApiError(0, "Não foi possível conectar ao servidor.", null);
  }
  if (res.status === 401 && retry && (getRefreshToken() || hasSessionHint()) && (await tryRefresh())) return apiBlob(path, false);
  if (!res.ok) throw new ApiError(res.status, "Não foi possível gerar o arquivo.", null);
  return res.blob();
}

/** Entrega (uma vez) o usuário que veio junto com a última renovação de sessão, se houver. */
export function takeSessionUser(): User | null {
  const u = sessionUser;
  sessionUser = null;
  return u;
}

/** Tenta recuperar a sessão ao abrir/recarregar a página (cookie HttpOnly). Devolve true se há sessão. */
export async function restoreSession(): Promise<boolean> {
  if (accessToken) return true;
  return tryRefresh();
}
