import { Plus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api, apiGet, peek } from "../api";
import { useAuth } from "../auth";
import ContactDetail from "../components/ContactDetail";
import ContactForm from "../components/ContactForm";
import { ErrorBanner, Modal, PageHeader, Spinner } from "../components/ui";
import { brl, errorMessage } from "../format";
import type { Board, Contact, Stage } from "../types";

const COLUMN_ACCENT: Record<Stage, string> = {
  new: "bg-slate-400",
  first_contact: "bg-sky-400",
  negotiating: "bg-wtx-blue",
  proposal_sent: "bg-amber-400",
  won: "bg-wtx-success",
  lost: "bg-wtx-danger",
};

export default function CRM() {
  const { user } = useAuth();
  const canWrite = user?.role !== "viewer";
  const [board, setBoard] = useState<Board | null>(() => peek<Board>("/crm/contacts/board/"));
  const [error, setError] = useState<unknown>(null);
  const [dragging, setDragging] = useState<Contact | null>(null);
  const [overStage, setOverStage] = useState<Stage | null>(null);
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<Contact | null>(null);
  const [lostFor, setLostFor] = useState<Contact | null>(null);
  const [lostReason, setLostReason] = useState("");

  const load = useCallback(async () => {
    try {
      setBoard(await apiGet<Board>("/crm/contacts/board/"));
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function move(contact: Contact, stage: Stage, reason = "") {
    if (contact.stage === stage) return;
    setError(null);
    try {
      await api(`/crm/contacts/${contact.id}/move/`, { method: "POST", body: JSON.stringify({ stage, lost_reason: reason }) });
    } catch (e) {
      setError(new Error(errorMessage(e)));
    }
    // Recarrega sempre: o servidor é a fonte da verdade para contagens e valores.
    await load();
  }

  function drop(stage: Stage) {
    const contact = dragging;
    setDragging(null);
    setOverStage(null);
    if (!contact || contact.stage === stage) return;
    if (stage === "lost") {
      setLostFor(contact);
      setLostReason("");
    } else {
      void move(contact, stage);
    }
  }

  return (
    <div>
      <PageHeader
        title="Funil de vendas"
        subtitle={canWrite ? "Arraste os cartões entre as colunas para mover o contato no funil." : "Funil comercial (somente leitura)."}
        actions={
          canWrite && (
            <button className="btn-primary" onClick={() => setCreating(true)}>
              <Plus size={16} /> Novo lead
            </button>
          )
        }
      />
      <ErrorBanner error={error} />
      {!board && !error && <Spinner />}

      {board && (
        <div className="-mx-4 snap-x snap-proximity scroll-px-4 overflow-x-auto px-4 pb-4 sm:-mx-6 sm:px-6 lg:mx-0 lg:px-0">
          <div className="flex min-w-max gap-3">
            {board.columns.map((col) => (
              <section
                key={col.stage}
                aria-label={col.label}
                onDragOver={(e) => {
                  if (!canWrite) return;
                  e.preventDefault();
                  setOverStage(col.stage);
                }}
                onDragLeave={() => setOverStage((s) => (s === col.stage ? null : s))}
                onDrop={() => drop(col.stage)}
                className={`flex max-h-[calc(100dvh-14rem)] w-[80vw] max-w-72 shrink-0 snap-start flex-col sm:w-72 rounded-xl border bg-wtx-surface transition-colors ${overStage === col.stage ? "border-wtx-blue" : "border-wtx-border"}`}
              >
                <header className="border-b border-wtx-border p-3">
                  <div className="flex items-center gap-2">
                    <span className={`h-2 w-2 rounded-full ${COLUMN_ACCENT[col.stage]}`} />
                    <h2 className="flex-1 truncate text-sm font-semibold">{col.label}</h2>
                    <span className="rounded bg-wtx-raised px-1.5 py-0.5 text-xs text-wtx-muted">{col.count}</span>
                  </div>
                  <div className="mt-1 text-xs text-wtx-muted">{brl(col.total_value)}</div>
                </header>
                <div className="flex-1 space-y-2 overflow-y-auto p-2">
                  {col.contacts.length === 0 && <div className="px-2 py-6 text-center text-xs text-wtx-muted">Nenhum contato</div>}
                  {col.contacts.map((c) => (
                    <article
                      key={c.id}
                      draggable={canWrite}
                      onDragStart={() => setDragging(c)}
                      onDragEnd={() => {
                        setDragging(null);
                        setOverStage(null);
                      }}
                      onClick={() => setSelected(c)}
                      className={`rounded-lg border border-wtx-border bg-wtx-bg p-3 transition-colors hover:border-wtx-blue/60 ${canWrite ? "cursor-grab active:cursor-grabbing" : "cursor-pointer"} ${dragging?.id === c.id ? "opacity-40" : ""}`}
                    >
                      <div className="truncate text-sm font-medium">{c.name}</div>
                      <div className="mt-0.5 truncate text-xs text-wtx-muted">{c.email || c.phone || "Sem contato"}</div>
                      <div className="mt-2 flex items-center justify-between text-xs">
                        <span className="tabular-nums">{brl(c.deal_value)}</span>
                        {c.responsible_name && <span className="max-w-[45%] truncate text-wtx-muted">{c.responsible_name}</span>}
                      </div>
                      {canWrite && (
                        // Alternativa ao arrastar: útil no celular e para teclado.
                        <select
                          className="mt-2 w-full rounded border border-wtx-border bg-wtx-surface px-2 py-1 text-xs text-wtx-muted"
                          value={c.stage}
                          aria-label={`Mover ${c.name}`}
                          onClick={(e) => e.stopPropagation()}
                          onChange={(e) => {
                            const stage = e.target.value as Stage;
                            if (stage === "lost") {
                              setLostFor(c);
                              setLostReason("");
                            } else void move(c, stage);
                          }}
                        >
                          {board.columns.map((o) => (
                            <option key={o.stage} value={o.stage}>{o.label}</option>
                          ))}
                        </select>
                      )}
                    </article>
                  ))}
                  {col.count > col.contacts.length && (
                    <div className="px-2 py-2 text-center text-xs text-wtx-muted">
                      Mostrando {col.contacts.length} de {col.count}. Veja todos em Clientes.
                    </div>
                  )}
                </div>
              </section>
            ))}
          </div>
        </div>
      )}

      {creating && (
        <Modal title="Novo lead" onClose={() => setCreating(false)}>
          <ContactForm
            defaultKind="lead"
            onCancel={() => setCreating(false)}
            onSaved={() => {
              setCreating(false);
              void load();
            }}
          />
        </Modal>
      )}

      {lostFor && (
        <Modal title={`Marcar ${lostFor.name} como perdido`} onClose={() => setLostFor(null)}>
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              const contact = lostFor;
              setLostFor(null);
              void move(contact, "lost", lostReason);
            }}
          >
            <label className="block space-y-1.5">
              <span className="text-xs text-wtx-muted">Motivo (opcional, ajuda a entender o funil)</span>
              <input className="input" value={lostReason} onChange={(e) => setLostReason(e.target.value)} maxLength={255} autoFocus />
            </label>
            <div className="flex justify-end gap-2">
              <button type="button" className="btn-ghost" onClick={() => setLostFor(null)}>Cancelar</button>
              <button className="btn-primary">Confirmar</button>
            </div>
          </form>
        </Modal>
      )}

      {selected && (
        <ContactDetail
          contact={selected}
          onClose={() => setSelected(null)}
          onChanged={() => void load()}
        />
      )}
    </div>
  );
}
