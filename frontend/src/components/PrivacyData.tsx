import { Download, Loader2, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, apiBlob, ApiError, clearDataCache, clearTokens } from "../api";
import { useAuth } from "../auth";

async function baixar(path: string, nome: string) {
  const blob = await apiBlob(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = nome;
  a.click();
  URL.revokeObjectURL(url);
}

/** Direitos do titular (LGPD): baixar os próprios dados, baixar os dados da empresa e excluir a conta. */
export default function PrivacyData({ isAdmin }: { isAdmin: boolean }) {
  const { user } = useAuth();
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [wipeCompany, setWipeCompany] = useState(false);
  const [needsCompany, setNeedsCompany] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function download(key: string, path: string, nome: string) {
    setBusy(key);
    setMsg(null);
    try {
      await baixar(path, nome);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Não foi possível baixar agora.");
    } finally {
      setBusy(null);
    }
  }

  async function remove(e: FormEvent) {
    e.preventDefault();
    setBusy("delete");
    setError(null);
    try {
      await api("/auth/me/delete/", {
        method: "POST",
        body: JSON.stringify({ confirm_email: email, password: password || undefined, delete_company: wipeCompany || undefined }),
      });
      clearTokens();
      clearDataCache();
      window.location.assign("/login");
    } catch (err) {
      if (err instanceof ApiError && (err.data as { code?: string } | null)?.code === "delete_company_required") setNeedsCompany(true);
      setError(err instanceof Error ? err.message : "Não foi possível excluir a conta.");
      setBusy(null);
    }
  }

  return (
    <section className="space-y-4" aria-labelledby="privacidade-dados">
      <div>
        <h2 id="privacidade-dados" className="text-lg font-semibold">Privacidade e dados</h2>
        <p className="mt-1 text-sm text-wtx-muted">
          Seus direitos pela LGPD. Veja a <Link to="/privacidade" className="text-wtx-blue-text hover:underline">Política de Privacidade</Link>.
        </p>
      </div>

      <div className="card divide-y divide-wtx-border">
        <div className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="min-w-[16rem] flex-1">
            <div className="font-medium">Baixar meus dados</div>
            <p className="text-sm text-wtx-muted">Perfil, aceite dos termos, histórico de acessos e conversas com a IA, em JSON.</p>
          </div>
          <button type="button" className="btn-ghost" disabled={busy !== null} onClick={() => void download("me", "/auth/me/export/", "meus-dados.json")}>
            {busy === "me" ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />} Baixar
          </button>
        </div>
        {isAdmin && (
          <div className="flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="min-w-[16rem] flex-1">
              <div className="font-medium">Baixar os dados da empresa</div>
              <p className="text-sm text-wtx-muted">Contatos, interações, tarefas, agenda, base de conhecimento e site, em JSON.</p>
            </div>
            <button type="button" className="btn-ghost" disabled={busy !== null} onClick={() => void download("co", "/auth/company/export/", "dados-da-empresa.json")}>
              {busy === "co" ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />} Baixar
            </button>
          </div>
        )}
        <div className="p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-[16rem] flex-1">
              <div className="font-medium">Excluir minha conta</div>
              <p className="text-sm text-wtx-muted">Ação definitiva. Se você for a única pessoa da empresa, a empresa e todos os dados dela também são apagados.</p>
            </div>
            {!open && (
              <button type="button" className="btn-ghost text-red-300" onClick={() => setOpen(true)}>
                <Trash2 size={16} /> Excluir conta
              </button>
            )}
          </div>
          {open && (
            <form onSubmit={remove} className="mt-4 grid gap-3 sm:max-w-md">
              <input className="input" type="email" placeholder={`Digite ${user?.email ?? "seu e-mail"} para confirmar`} aria-label="Confirme seu e-mail" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="off" />
              <input className="input" type="password" placeholder="Sua senha (se a conta tiver senha)" aria-label="Senha" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
              {needsCompany && (
                <label className="flex items-start gap-3 text-sm">
                  <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0" checked={wipeCompany} onChange={(e) => setWipeCompany(e.target.checked)} />
                  <span>Entendo que a empresa e todos os dados dela serão apagados para sempre, e a assinatura paga será cancelada.</span>
                </label>
              )}
              {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
              <div className="flex gap-3">
                <button type="submit" className="btn-primary !bg-red-600" disabled={busy !== null || (needsCompany && !wipeCompany)}>
                  {busy === "delete" ? <Loader2 size={16} className="animate-spin" /> : null} Excluir definitivamente
                </button>
                <button type="button" className="btn-ghost" onClick={() => { setOpen(false); setError(null); setNeedsCompany(false); setWipeCompany(false); }}>Cancelar</button>
              </div>
            </form>
          )}
        </div>
      </div>
      {msg && <p role="alert" className="text-sm text-red-300">{msg}</p>}
    </section>
  );
}
