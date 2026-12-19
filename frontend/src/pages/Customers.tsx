import { Plus, Search } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { apiGet, peek } from "../api";
import { useAuth } from "../auth";
import ContactDetail from "../components/ContactDetail";
import ContactForm from "../components/ContactForm";
import { Badge, Empty, ErrorBanner, Modal, PageHeader, Spinner } from "../components/ui";
import { brl, dateBR } from "../format";
import { ORIGINS, STAGES, type Contact, type Page } from "../types";

export default function Customers() {
  const { user } = useAuth();
  const canWrite = user?.role !== "viewer";
  const [data, setData] = useState<Page<Contact> | null>(() => peek<Page<Contact>>("/crm/contacts/?page=1"));
  const [error, setError] = useState<unknown>(null);
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<Contact | null>(null);

  const load = useCallback(async () => {
    const params = new URLSearchParams({ page: String(page) });
    if (search.trim()) params.set("search", search.trim());
    if (kind) params.set("kind", kind);
    try {
      setError(null);
      setData(await apiGet<Page<Contact>>(`/crm/contacts/?${params}`));
    } catch (e) {
      setError(e);
    }
  }, [page, search, kind]);

  // Pequeno atraso na busca para não consultar a API a cada tecla.
  useEffect(() => {
    const t = setTimeout(() => void load(), 250);
    return () => clearTimeout(t);
  }, [load]);

  const totalPages = data ? Math.max(1, Math.ceil(data.count / 25)) : 1;

  return (
    <div>
      <PageHeader
        title="Clientes"
        subtitle="Clientes e potenciais clientes da sua empresa."
        actions={
          canWrite && (
            <button className="btn-primary" onClick={() => setCreating(true)}>
              <Plus size={16} /> Novo contato
            </button>
          )
        }
      />

      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-[12rem] flex-1 sm:max-w-sm">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-wtx-muted" />
          <input
            className="input !pl-9"
            placeholder="Buscar por nome, e-mail ou telefone"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <select className="input w-auto" value={kind} onChange={(e) => { setKind(e.target.value); setPage(1); }} aria-label="Tipo">
          <option value="">Todos</option>
          <option value="customer">Clientes</option>
          <option value="lead">Potenciais clientes</option>
        </select>
      </div>

      <ErrorBanner error={error} />
      {!data && !error && <Spinner />}
      {data && data.results.length === 0 && (
        <Empty>{search || kind ? "Nenhum contato encontrado com esses filtros." : "Nenhum contato cadastrado ainda."}</Empty>
      )}

      {data && data.results.length > 0 && (
        <>
          <div className="card hidden overflow-hidden md:block">
            <table className="w-full text-sm">
              <thead className="border-b border-wtx-border text-left text-xs text-wtx-muted">
                <tr>
                  <th className="p-3 font-medium">Nome</th>
                  <th className="p-3 font-medium">Contato</th>
                  <th className="p-3 font-medium">Etapa</th>
                  <th className="p-3 font-medium">Origem</th>
                  <th className="p-3 text-right font-medium">Valor</th>
                  <th className="p-3 font-medium">Desde</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-wtx-border">
                {data.results.map((c) => (
                  <tr key={c.id} className="cursor-pointer hover:bg-wtx-raised" onClick={() => setSelected(c)}>
                    <td className="p-3 font-medium">
                      {c.name} <Badge tone={c.kind === "customer" ? "green" : "blue"}>{c.kind === "customer" ? "Cliente" : "Lead"}</Badge>
                    </td>
                    <td className="p-3 text-wtx-muted">{c.email || c.phone || "—"}</td>
                    <td className="p-3">{STAGES.find((s) => s.value === c.stage)?.label}</td>
                    <td className="p-3 text-wtx-muted">{ORIGINS.find((o) => o.value === c.origin)?.label}</td>
                    <td className="p-3 text-right tabular-nums">{brl(c.deal_value)}</td>
                    <td className="p-3 text-wtx-muted">{dateBR(c.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <ul className="space-y-2 md:hidden">
            {data.results.map((c) => (
              <li key={c.id}>
                <button className="card w-full p-4 text-left" onClick={() => setSelected(c)}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-medium">{c.name}</span>
                    <Badge tone={c.kind === "customer" ? "green" : "blue"}>{c.kind === "customer" ? "Cliente" : "Lead"}</Badge>
                  </div>
                  <div className="mt-1 truncate text-xs text-wtx-muted">{c.email || c.phone || "Sem contato"}</div>
                  <div className="mt-1 text-xs text-wtx-muted">{STAGES.find((s) => s.value === c.stage)?.label} · {brl(c.deal_value)}</div>
                </button>
              </li>
            ))}
          </ul>

          <div className="mt-4 flex items-center justify-between text-xs text-wtx-muted">
            <span>{data.count} contato(s)</span>
            <div className="flex items-center gap-2">
              <button className="btn-ghost" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Anterior</button>
              <span>{page} / {totalPages}</span>
              <button className="btn-ghost" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Próxima</button>
            </div>
          </div>
        </>
      )}

      {creating && (
        <Modal title="Novo contato" onClose={() => setCreating(false)}>
          <ContactForm
            onCancel={() => setCreating(false)}
            onSaved={() => {
              setCreating(false);
              void load();
            }}
          />
        </Modal>
      )}
      {selected && <ContactDetail contact={selected} onClose={() => setSelected(null)} onChanged={() => void load()} />}
    </div>
  );
}
