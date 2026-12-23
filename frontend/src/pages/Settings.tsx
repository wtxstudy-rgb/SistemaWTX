import { Loader2, UserPlus, UserX } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError, type User } from "../api";
import { useAuth } from "../auth";
import PrivacyData from "../components/PrivacyData";
import TwoFactorCard from "../components/TwoFactorCard";

type Member = Pick<User, "id" | "email" | "first_name" | "last_name" | "role"> & { is_active: boolean };
type Page = { results: Member[] };

const ROLES: { value: Member["role"]; label: string }[] = [
  { value: "admin", label: "Administrador" },
  { value: "manager", label: "Gerente" },
  { value: "staff", label: "Funcionário" },
  { value: "viewer", label: "Visualizador" },
];

export default function Settings() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin" && !user.is_platform_admin;
  const [members, setMembers] = useState<Member[]>([]);
  const [loading, setLoading] = useState(isAdmin);
  const [error, setError] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Member["role"]>("staff");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api<Page>("/auth/users/");
      setMembers(data.results);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erro ao carregar usuários.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isAdmin) void load();
  }, [isAdmin, load]);

  async function add(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api("/auth/users/", { method: "POST", body: JSON.stringify({ email, password, role }) });
      setEmail("");
      setPassword("");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao criar usuário.");
    } finally {
      setBusy(false);
    }
  }

  async function deactivate(m: Member) {
    if (!confirm(`Desativar ${m.email}?`)) return;
    setError(null);
    try {
      await api(`/auth/users/${m.id}/`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao desativar usuário.");
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-[22px] font-semibold leading-tight sm:text-[28px]">Configurações</h1>
        <p className="mt-1 text-sm text-wtx-muted">Empresa, usuários e funções.</p>
      </div>

      <section className="card p-5">
        <div className="text-xs text-wtx-muted">Empresa</div>
        <div className="mt-1 text-lg font-semibold">{user?.company_name ?? "Plataforma WTX"}</div>
      </section>

      <TwoFactorCard />

      {!isAdmin ? (
        <p className="text-sm text-wtx-muted">A gestão de usuários está disponível apenas para administradores da empresa.</p>
      ) : (
        <section className="space-y-4">
          <h2 className="text-sm font-semibold">Usuários</h2>

          {error && (
            <div role="alert" className="rounded-lg border border-wtx-danger/40 bg-wtx-danger/10 px-3 py-2 text-sm text-red-300">
              {error}
            </div>
          )}

          <form onSubmit={add} className="card grid gap-3 p-4 sm:grid-cols-[1fr_1fr_auto_auto]">
            <input className="input" type="email" placeholder="E-mail" value={email} onChange={(e) => setEmail(e.target.value)} required />
            <input
              className="input"
              type="password"
              placeholder="Senha inicial (mín. 10)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={10}
              autoComplete="new-password"
            />
            <select className="input" value={role} onChange={(e) => setRole(e.target.value as Member["role"])}>
              {ROLES.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
            <button className="btn-primary" disabled={busy}>
              {busy ? <Loader2 size={16} className="animate-spin" /> : <UserPlus size={16} />} Adicionar
            </button>
          </form>

          <div className="card divide-y divide-wtx-border">
            {loading && <div className="p-4 text-sm text-wtx-muted">Carregando…</div>}
            {members.map((m) => (
              <div key={m.id} className="flex items-center gap-3 p-4">
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium">{m.email}</div>
                  <div className="text-xs text-wtx-muted">
                    {ROLES.find((r) => r.value === m.role)?.label}
                    {!m.is_active && " · desativado"}
                  </div>
                </div>
                {m.is_active && m.id !== user?.id && (
                  <button className="btn-ghost" onClick={() => void deactivate(m)} aria-label={`Desativar ${m.email}`}>
                    <UserX size={16} />
                  </button>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {user && !user.is_platform_admin && <PrivacyData isAdmin={isAdmin} />}
    </div>
  );
}
