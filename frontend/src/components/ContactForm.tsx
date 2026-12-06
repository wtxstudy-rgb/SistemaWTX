import { Loader2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { errorMessage } from "../format";
import { ORIGINS, type Contact, type Kind } from "../types";
import { Field } from "./ui";

type Props = { contact?: Contact; defaultKind?: Kind; onSaved: (c: Contact) => void; onCancel: () => void };

export default function ContactForm({ contact, defaultKind = "lead", onSaved, onCancel }: Props) {
  const [form, setForm] = useState({
    name: contact?.name ?? "",
    email: contact?.email ?? "",
    phone: contact?.phone ?? "",
    kind: contact?.kind ?? defaultKind,
    origin: contact?.origin ?? "other",
    deal_value: contact?.deal_value ?? "0",
    notes: contact?.notes ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof form, v: string) => setForm((f) => ({ ...f, [k]: v }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const saved = await api<Contact>(contact ? `/crm/contacts/${contact.id}/` : "/crm/contacts/", {
        method: contact ? "PATCH" : "POST",
        body: JSON.stringify(form),
      });
      onSaved(saved);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <Field label="Nome *">
        <input className="input" value={form.name} onChange={(e) => set("name", e.target.value)} required maxLength={150} autoFocus />
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="E-mail">
          <input className="input" type="email" value={form.email} onChange={(e) => set("email", e.target.value)} />
        </Field>
        <Field label="Telefone">
          <input className="input" value={form.phone} onChange={(e) => set("phone", e.target.value)} maxLength={30} />
        </Field>
        <Field label="Tipo">
          <select className="input" value={form.kind} onChange={(e) => set("kind", e.target.value)} disabled={!!contact}>
            <option value="lead">Potencial cliente</option>
            <option value="customer">Cliente</option>
          </select>
        </Field>
        <Field label="Origem">
          <select className="input" value={form.origin} onChange={(e) => set("origin", e.target.value)}>
            {ORIGINS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
        </Field>
      </div>
      <Field label="Valor do negócio (R$)">
        <input className="input" type="number" min="0" step="0.01" value={form.deal_value} onChange={(e) => set("deal_value", e.target.value)} />
      </Field>
      <Field label="Observações">
        <textarea className="input min-h-20" value={form.notes} onChange={(e) => set("notes", e.target.value)} />
      </Field>
      {error && <div role="alert" className="rounded-lg border border-wtx-danger/40 bg-wtx-danger/10 px-3 py-2 text-sm text-red-300">{error}</div>}
      <div className="flex justify-end gap-2 pt-1">
        <button type="button" className="btn-ghost" onClick={onCancel}>Cancelar</button>
        <button className="btn-primary" disabled={busy}>
          {busy && <Loader2 size={16} className="animate-spin" />} Salvar
        </button>
      </div>
    </form>
  );
}
