import { Check, Loader2, Pencil, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { dateBR, dateTimeBR, errorMessage } from "../format";
import { INTERACTION_TYPES, ORIGINS, STAGES, type Contact, type Interaction, type Page, type Task } from "../types";
import ContactForm from "./ContactForm";
import { Badge, ErrorBanner, Modal } from "./ui";
import { brl } from "../format";

type Props = { contact: Contact; onClose: () => void; onChanged: () => void };

export default function ContactDetail({ contact: initial, onClose, onChanged }: Props) {
  const { user } = useAuth();
  const canWrite = user?.role !== "viewer";
  const canDelete = user?.role === "admin" || user?.role === "manager";
  const [contact, setContact] = useState(initial);
  const [editing, setEditing] = useState(false);
  const [interactions, setInteractions] = useState<Interaction[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [type, setType] = useState("note");
  const [content, setContent] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskDue, setTaskDue] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [i, t] = await Promise.all([
        api<Page<Interaction>>(`/crm/interactions/?contact=${contact.id}`),
        api<Page<Task>>(`/crm/tasks/?contact=${contact.id}`),
      ]);
      setInteractions(i.results);
      setTasks(t.results);
    } catch (e) {
      setError(e);
    }
  }, [contact.id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await load();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const addInteraction = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      await api("/crm/interactions/", { method: "POST", body: JSON.stringify({ contact: contact.id, type, content }) });
      setContent("");
    });
  };

  const addTask = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      await api("/crm/tasks/", {
        method: "POST",
        body: JSON.stringify({ contact: contact.id, title: taskTitle, due_date: taskDue || null }),
      });
      setTaskTitle("");
      setTaskDue("");
    });
  };

  const toggleTask = (t: Task) =>
    run(() => api(`/crm/tasks/${t.id}/`, { method: "PATCH", body: JSON.stringify({ done: !t.done }) }));

  async function remove() {
    if (!confirm(`Excluir ${contact.name}? Interações e tarefas também serão excluídas.`)) return;
    try {
      await api(`/crm/contacts/${contact.id}/`, { method: "DELETE" });
      onChanged();
      onClose();
    } catch (e) {
      setError(new Error(errorMessage(e)));
    }
  }

  if (editing) {
    return (
      <Modal title="Editar contato" onClose={() => setEditing(false)}>
        <ContactForm
          contact={contact}
          onCancel={() => setEditing(false)}
          onSaved={(c) => {
            setContact(c);
            setEditing(false);
            onChanged();
          }}
        />
      </Modal>
    );
  }

  const stageLabel = STAGES.find((s) => s.value === contact.stage)?.label;
  const originLabel = ORIGINS.find((o) => o.value === contact.origin)?.label;

  return (
    <Modal title={contact.name} onClose={onClose}>
      <ErrorBanner error={error} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Badge tone={contact.kind === "customer" ? "green" : "blue"}>{contact.kind === "customer" ? "Cliente" : "Potencial cliente"}</Badge>
        <Badge>{stageLabel}</Badge>
        {originLabel && <Badge>{originLabel}</Badge>}
        <div className="ml-auto flex gap-1">
          {canWrite && (
            <button className="btn-ghost !p-1.5" onClick={() => setEditing(true)} aria-label="Editar">
              <Pencil size={16} />
            </button>
          )}
          {canDelete && (
            <button className="btn-ghost !p-1.5 hover:!text-red-300" onClick={() => void remove()} aria-label="Excluir">
              <Trash2 size={16} />
            </button>
          )}
        </div>
      </div>

      <dl className="mb-5 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        <dt className="text-wtx-muted">E-mail</dt><dd className="truncate">{contact.email || "—"}</dd>
        <dt className="text-wtx-muted">Telefone</dt><dd>{contact.phone || "—"}</dd>
        <dt className="text-wtx-muted">Valor do negócio</dt><dd>{brl(contact.deal_value)}</dd>
        <dt className="text-wtx-muted">Responsável</dt><dd className="truncate">{contact.responsible_name ?? "—"}</dd>
        <dt className="text-wtx-muted">Cadastrado em</dt><dd>{dateBR(contact.created_at)}</dd>
        {contact.lost_reason && (<><dt className="text-wtx-muted">Motivo da perda</dt><dd>{contact.lost_reason}</dd></>)}
      </dl>
      {contact.notes && <p className="mb-5 whitespace-pre-wrap rounded-lg bg-wtx-bg p-3 text-sm text-wtx-muted">{contact.notes}</p>}

      <section className="mb-6">
        <h3 className="mb-2 text-sm font-semibold">Tarefas de acompanhamento</h3>
        {canWrite && (
          <form onSubmit={addTask} className="mb-3 flex flex-wrap gap-2">
            <input className="input min-w-0 flex-1" placeholder="Nova tarefa" value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} required maxLength={200} />
            <input className="input w-auto" type="date" value={taskDue} onChange={(e) => setTaskDue(e.target.value)} aria-label="Prazo" />
            <button className="btn-primary" disabled={busy}>Adicionar</button>
          </form>
        )}
        {tasks.length === 0 ? (
          <p className="text-xs text-wtx-muted">Nenhuma tarefa.</p>
        ) : (
          <ul className="space-y-1">
            {tasks.map((t) => (
              <li key={t.id} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-wtx-raised">
                <button
                  disabled={!canWrite || busy}
                  onClick={() => void toggleTask(t)}
                  aria-label={t.done ? "Reabrir tarefa" : "Concluir tarefa"}
                  className={`flex h-5 w-5 shrink-0 items-center justify-center rounded border ${t.done ? "border-wtx-success bg-wtx-success/20 text-wtx-success" : "border-wtx-border"}`}
                >
                  {t.done && <Check size={13} />}
                </button>
                <span className={`min-w-0 flex-1 truncate ${t.done ? "text-wtx-muted line-through" : ""}`}>{t.title}</span>
                {t.due_date && (
                  <span className={`text-xs ${!t.done && t.due_date < new Date().toISOString().slice(0, 10) ? "text-red-300" : "text-wtx-muted"}`}>
                    {dateBR(`${t.due_date}T12:00:00`)}
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h3 className="mb-2 text-sm font-semibold">Histórico de interações</h3>
        {canWrite && (
          <form onSubmit={addInteraction} className="mb-3 space-y-2">
            <div className="flex gap-2">
              <select className="input w-auto" value={type} onChange={(e) => setType(e.target.value)} aria-label="Tipo de interação">
                {INTERACTION_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>{t.label}</option>
                ))}
              </select>
              <input className="input min-w-0 flex-1" placeholder="O que aconteceu?" value={content} onChange={(e) => setContent(e.target.value)} required />
              <button className="btn-primary" disabled={busy}>
                {busy ? <Loader2 size={16} className="animate-spin" /> : "Registrar"}
              </button>
            </div>
          </form>
        )}
        {interactions.length === 0 ? (
          <p className="text-xs text-wtx-muted">Nenhuma interação registrada.</p>
        ) : (
          <ul className="space-y-3">
            {interactions.map((i) => (
              <li key={i.id} className="border-l-2 border-wtx-border pl-3 text-sm">
                <div className="text-xs text-wtx-muted">
                  {INTERACTION_TYPES.find((t) => t.value === i.type)?.label} · {i.author_name ?? "—"} · {dateTimeBR(i.created_at)}
                </div>
                <div className="whitespace-pre-wrap">{i.content}</div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </Modal>
  );
}
