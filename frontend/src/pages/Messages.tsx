import { Mail, MessageSquare, Plus, Search, Send } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge, Empty, ErrorBanner, Field, Modal, PageHeader, Spinner } from "../components/ui";
import { dateTimeBR } from "../format";
import { STAGES, type Page } from "../types";

type Channel = "email" | "sms";
type Kind = "transactional" | "alert" | "promo";
type Template = { id: number; name: string; channel: Channel; subject: string; body: string; html_body: string };
type Campaign = {
  id: number; name: string; kind: "promo" | "alert"; template: number; template_name: string; channel: Channel;
  audience_stage: string; audience_kind: string; scheduled_at: string | null; status: "draft" | "queued";
  queued_count: number; skipped_count: number;
};
type Msg = {
  id: number; channel: Channel; kind: Kind; to: string; subject: string; status: "queued" | "sending" | "sent" | "failed" | "skipped";
  attempts: number; error: string; scheduled_at: string; sent_at: string | null; contact_name: string | null; campaign_name: string | null;
};
type Person = { id: number; name: string; email: string; phone: string; email_promo: boolean; sms_promo: boolean; unsubscribed: boolean; consent_source: string };
type Status = {
  variables: Record<string, string>;
  email: { configured: boolean };
  sms: { configured: boolean; provider: string };
  usage: Record<Channel, { allowed: boolean; limit: number; used: number }>;
};

const CHANNEL = { email: "E-mail", sms: "SMS" } as const;
const KIND = { transactional: "Aviso", alert: "Alerta", promo: "Promoção" } as const;
const STATUS: Record<Msg["status"], { label: string; tone: "neutral" | "blue" | "green" | "red" | "amber" }> = {
  queued: { label: "Na fila", tone: "blue" },
  sending: { label: "Enviando", tone: "blue" },
  sent: { label: "Enviada", tone: "green" },
  failed: { label: "Falhou", tone: "red" },
  skipped: { label: "Não enviada", tone: "amber" },
};
const TABS = [
  { id: "templates", label: "Modelos" },
  { id: "campaigns", label: "Campanhas" },
  { id: "history", label: "Histórico" },
  { id: "audience", label: "Autorizações" },
] as const;
type Tab = (typeof TABS)[number]["id"];

const post = <T,>(path: string, body?: unknown) => api<T>(path, { method: "POST", ...(body === undefined ? {} : { body: JSON.stringify(body) }) });

function Banner({ status }: { status: Status }) {
  const notes: string[] = [];
  if (!status.email.configured) notes.push("O envio de e-mail ainda não foi configurado no servidor: as mensagens ficam registradas, mas não saem.");
  if (status.usage.sms.allowed && !status.sms.configured) notes.push("O envio de SMS ainda não foi configurado no servidor.");
  return (
    <div className="mb-5 space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        {(["email", "sms"] as const).map((ch) => {
          const u = status.usage[ch];
          const pct = u.limit ? Math.min(100, (u.used / u.limit) * 100) : 0;
          return (
            <div key={ch} className="card p-4">
              <div className="flex items-center justify-between text-sm">
                <span className="flex items-center gap-2 font-medium">{ch === "email" ? <Mail size={15} /> : <MessageSquare size={15} />} {CHANNEL[ch]}</span>
                {u.allowed ? <span className="tabular-nums text-wtx-muted">{u.used} / {u.limit} hoje</span> : <Badge tone="amber">Não incluído no plano</Badge>}
              </div>
              {u.allowed && <div className="mt-2 h-1.5 overflow-hidden rounded bg-wtx-raised"><div className="h-full bg-wtx-blue" style={{ width: `${pct}%` }} /></div>}
            </div>
          );
        })}
      </div>
      {notes.map((n) => <div key={n} role="status" className="rounded-ctl border border-wtx-warn/40 bg-wtx-warn/10 px-3.5 py-2.5 text-sm text-amber-200">{n}</div>)}
    </div>
  );
}

/* ------------------------------------------------------------------ Modelos */

function TemplateForm({ initial, variables, onDone, onCancel }: { initial: Template | null; variables: Record<string, string>; onDone: () => void; onCancel: () => void }) {
  const [f, setF] = useState({ name: initial?.name ?? "", channel: initial?.channel ?? ("email" as Channel), subject: initial?.subject ?? "", body: initial?.body ?? "", html_body: initial?.html_body ?? "" });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api(initial ? `/messaging/templates/${initial.id}/` : "/messaging/templates/", { method: initial ? "PATCH" : "POST", body: JSON.stringify(f) });
      onDone();
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <ErrorBanner error={error} />
      <Field label="Nome do modelo"><input className="input" required maxLength={120} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
      <Field label="Canal">
        <select className="input" value={f.channel} onChange={(e) => setF({ ...f, channel: e.target.value as Channel })}>
          <option value="email">E-mail</option>
          <option value="sms">SMS</option>
        </select>
      </Field>
      {f.channel === "email" && <Field label="Assunto"><input className="input" required maxLength={200} value={f.subject} onChange={(e) => setF({ ...f, subject: e.target.value })} /></Field>}
      <Field label="Mensagem" hint={f.channel === "sms" ? `${f.body.length}/480 caracteres` : undefined}>
        <textarea className="input min-h-[120px]" required maxLength={f.channel === "sms" ? 480 : 5000} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
      </Field>
      <div className="flex flex-wrap gap-1.5 text-xs" aria-label="Variáveis disponíveis">
        {Object.entries(variables).map(([name, help]) => (
          <button type="button" key={name} title={help} className="rounded-md bg-wtx-raised px-2 py-1 text-wtx-muted hover:text-wtx-text" onClick={() => setF({ ...f, body: `${f.body}{{ ${name} }}` })}>
            {`{{ ${name} }}`}
          </button>
        ))}
      </div>
      {f.channel === "email" && (
        <Field label="Versão em HTML (opcional)" hint="Se preencher, o e-mail sai formatado; o texto acima continua como alternativa.">
          <textarea className="input min-h-[90px] font-mono text-xs" value={f.html_body} onChange={(e) => setF({ ...f, html_body: e.target.value })} />
        </Field>
      )}
      <p className="text-xs text-wtx-muted">Promoções recebem automaticamente o link para o cliente parar de receber mensagens.</p>
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onCancel}>Cancelar</button>
        <button className="btn-primary" disabled={busy}>{busy ? "Salvando…" : "Salvar"}</button>
      </div>
    </form>
  );
}

function Templates({ status, canWrite }: { status: Status; canWrite: boolean }) {
  const [data, setData] = useState<Page<Template> | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [editing, setEditing] = useState<Template | "new" | null>(null);
  const [confirmDel, setConfirmDel] = useState<number | null>(null);
  const load = useCallback(() => api<Page<Template>>("/messaging/templates/").then(setData).catch(setError), []);
  useEffect(() => { void load(); }, [load]);

  async function remove(id: number) {
    try {
      await api(`/messaging/templates/${id}/`, { method: "DELETE" });
      setConfirmDel(null);
      await load();
    } catch (e) {
      setError(e);
      setConfirmDel(null);
    }
  }

  return (
    <div>
      {canWrite && <div className="mb-4 flex justify-end"><button className="btn-primary w-full justify-center sm:w-auto" onClick={() => setEditing("new")}><Plus size={16} /> Novo modelo</button></div>}
      <ErrorBanner error={error} />
      {!data && !error && <Spinner />}
      {data && data.results.length === 0 && <Empty icon={Mail}>Nenhum modelo ainda. Um modelo é o texto pronto que você reaproveita em avisos e campanhas.</Empty>}
      <ul className="space-y-2">
        {data?.results.map((t) => (
          <li key={t.id} className="card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <span className="font-medium">{t.name}</span> <Badge tone="blue">{CHANNEL[t.channel]}</Badge>
                {t.subject && <div className="truncate text-sm text-wtx-muted">{t.subject}</div>}
              </div>
              {canWrite && (
                <div className="flex gap-1">
                  <button className="btn-ghost" onClick={() => setEditing(t)}>Editar</button>
                  {confirmDel === t.id ? (
                    <button className="btn-ghost !text-red-300" onClick={() => void remove(t.id)}>Confirmar exclusão</button>
                  ) : (
                    <button className="btn-ghost" onClick={() => setConfirmDel(t.id)}>Excluir</button>
                  )}
                </div>
              )}
            </div>
            <p className="mt-2 line-clamp-2 whitespace-pre-line text-sm text-wtx-muted">{t.body}</p>
          </li>
        ))}
      </ul>
      {editing && (
        <Modal title={editing === "new" ? "Novo modelo" : "Editar modelo"} onClose={() => setEditing(null)}>
          <TemplateForm initial={editing === "new" ? null : editing} variables={status.variables} onCancel={() => setEditing(null)} onDone={() => { setEditing(null); void load(); }} />
        </Modal>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- Campanhas */

function CampaignForm({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [f, setF] = useState({ name: "", kind: "promo", template: 0, audience_stage: "", scheduled_at: "" });
  const [error, setError] = useState<unknown>(null);
  useEffect(() => { api<Page<Template>>("/messaging/templates/").then((p) => { setTemplates(p.results); if (p.results[0]) setF((x) => ({ ...x, template: p.results[0].id })); }).catch(setError); }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      await post("/messaging/campaigns/", { ...f, scheduled_at: f.scheduled_at ? new Date(f.scheduled_at).toISOString() : null });
      onDone();
    } catch (err) {
      setError(err);
    }
  }

  if (templates.length === 0 && !error) return <p className="text-sm text-wtx-muted">Crie um modelo antes de criar uma campanha.</p>;
  return (
    <form onSubmit={submit} className="space-y-3">
      <ErrorBanner error={error} />
      <Field label="Nome da campanha"><input className="input" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
      <Field label="Modelo">
        <select className="input" value={f.template} onChange={(e) => setF({ ...f, template: Number(e.target.value) })}>
          {templates.map((t) => <option key={t.id} value={t.id}>{t.name} ({CHANNEL[t.channel]})</option>)}
        </select>
      </Field>
      <Field label="Tipo">
        <select className="input" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
          <option value="promo">Promoção (só quem autorizou)</option>
          <option value="alert">Alerta (aviso importante)</option>
        </select>
      </Field>
      <Field label="Para quem" hint="Contatos do seu funil de vendas.">
        <select className="input" value={f.audience_stage} onChange={(e) => setF({ ...f, audience_stage: e.target.value })}>
          <option value="">Todos os contatos</option>
          {STAGES.map((s) => <option key={s.value} value={s.value}>Somente: {s.label}</option>)}
        </select>
      </Field>
      <Field label="Agendar para (opcional)"><input type="datetime-local" className="input" value={f.scheduled_at} onChange={(e) => setF({ ...f, scheduled_at: e.target.value })} /></Field>
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onCancel}>Cancelar</button>
        <button className="btn-primary">Criar rascunho</button>
      </div>
    </form>
  );
}

function Campaigns({ canWrite, onChanged }: { canWrite: boolean; onChanged: () => void }) {
  const [data, setData] = useState<Page<Campaign> | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [creating, setCreating] = useState(false);
  const [review, setReview] = useState<{ campaign: Campaign; eligible: number; skipped: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api<Page<Campaign>>("/messaging/campaigns/").then(setData).catch(setError), []);
  useEffect(() => { void load(); }, [load]);

  async function openReview(campaign: Campaign) {
    try {
      setError(null);
      const r = await api<{ eligible: number; skipped: number }>(`/messaging/campaigns/${campaign.id}/preview/`);
      setReview({ campaign, ...r });
    } catch (e) {
      setError(e);
    }
  }

  async function send() {
    if (!review) return;
    setBusy(true);
    try {
      await post(`/messaging/campaigns/${review.campaign.id}/enqueue/`);
      setReview(null);
      await load();
      onChanged();
    } catch (e) {
      setError(e);
      setReview(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      {canWrite && <div className="mb-4 flex justify-end"><button className="btn-primary" onClick={() => setCreating(true)}><Plus size={16} /> Nova campanha</button></div>}
      <ErrorBanner error={error} />
      {!data && !error && <Spinner />}
      {data && data.results.length === 0 && <Empty icon={Send}>Nenhuma campanha ainda. Crie uma para enviar uma promoção ou alerta a vários contatos de uma vez.</Empty>}
      <ul className="space-y-2">
        {data?.results.map((c) => (
          <li key={c.id} className="card flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="min-w-0">
              <span className="font-medium">{c.name}</span> <Badge tone={c.status === "queued" ? "green" : "neutral"}>{c.status === "queued" ? "Enviada para a fila" : "Rascunho"}</Badge>
              <div className="text-sm text-wtx-muted">
                {c.template_name} · {CHANNEL[c.channel]} · {c.kind === "promo" ? "Promoção" : "Alerta"}
                {c.audience_stage ? ` · ${STAGES.find((s) => s.value === c.audience_stage)?.label}` : " · Todos"}
                {c.status === "queued" && ` · ${c.queued_count} mensagens, ${c.skipped_count} ignoradas`}
              </div>
            </div>
            {canWrite && c.status === "draft" && <button className="btn-secondary" onClick={() => void openReview(c)}>Revisar e enviar</button>}
          </li>
        ))}
      </ul>
      {creating && <Modal title="Nova campanha" onClose={() => setCreating(false)}><CampaignForm onCancel={() => setCreating(false)} onDone={() => { setCreating(false); void load(); }} /></Modal>}
      {review && (
        <Modal title={`Enviar “${review.campaign.name}”?`} onClose={() => setReview(null)}>
          <div className="space-y-3 text-sm">
            <p><strong>{review.eligible}</strong> contato(s) vão receber. <strong>{review.skipped}</strong> serão ignorados (sem autorização, sem {review.campaign.channel === "email" ? "e-mail" : "telefone"} ou fora do público).</p>
            {review.eligible === 0 && <p className="text-amber-300">Ninguém receberia esta campanha. Confira a aba “Autorizações”.</p>}
            <p className="text-wtx-muted">Depois de enviada para a fila, a campanha não pode ser alterada nem cancelada.</p>
            <div className="flex justify-end gap-2">
              <button className="btn-secondary" onClick={() => setReview(null)}>Voltar</button>
              <button className="btn-primary" disabled={busy || review.eligible === 0} onClick={() => void send()}>{busy ? "Enviando…" : `Enviar para ${review.eligible}`}</button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- Histórico */

function History({ canWrite }: { canWrite: boolean }) {
  const [data, setData] = useState<Page<Msg> | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [status, setStatus] = useState("");
  const [channel, setChannel] = useState("");
  const [page, setPage] = useState(1);
  const load = useCallback(() => {
    const p = new URLSearchParams({ page: String(page) });
    if (status) p.set("status", status);
    if (channel) p.set("channel", channel);
    return api<Page<Msg>>(`/messaging/messages/?${p}`).then((d) => { setError(null); setData(d); }).catch(setError);
  }, [page, status, channel]);
  useEffect(() => { void load(); const t = setInterval(() => void load(), 15000); return () => clearInterval(t); }, [load]);

  async function requeue(id: number) {
    try { await post(`/messaging/messages/${id}/requeue/`); await load(); } catch (e) { setError(e); }
  }
  const totalPages = data ? Math.max(1, Math.ceil(data.count / 25)) : 1;

  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-2">
        <select className="input w-auto" aria-label="Situação" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">Todas as situações</option>
          {Object.entries(STATUS).map(([v, s]) => <option key={v} value={v}>{s.label}</option>)}
        </select>
        <select className="input w-auto" aria-label="Canal" value={channel} onChange={(e) => { setChannel(e.target.value); setPage(1); }}>
          <option value="">E-mail e SMS</option>
          <option value="email">E-mail</option>
          <option value="sms">SMS</option>
        </select>
      </div>
      <ErrorBanner error={error} />
      {!data && !error && <Spinner />}
      {data && data.results.length === 0 && <Empty icon={Send}>Nenhuma mensagem {status || channel ? "com esses filtros" : "enviada ainda"}.</Empty>}
      <ul className="space-y-2">
        {data?.results.map((m) => (
          <li key={m.id} className="card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <Badge tone={STATUS[m.status].tone}>{STATUS[m.status].label}</Badge> <Badge>{CHANNEL[m.channel]}</Badge> <Badge>{KIND[m.kind]}</Badge>
                <span className="ml-2 text-sm font-medium">{m.contact_name ?? m.to}</span>
                <span className="ml-2 text-xs text-wtx-muted">{m.to}</span>
              </div>
              <div className="flex items-center gap-2 text-xs text-wtx-muted">
                {dateTimeBR(m.sent_at ?? m.scheduled_at)}
                {canWrite && (m.status === "failed" || m.status === "skipped") && <button className="btn-ghost !py-1" onClick={() => void requeue(m.id)}>Reenviar</button>}
              </div>
            </div>
            {(m.subject || m.campaign_name) && <div className="mt-1 truncate text-sm text-wtx-muted">{m.subject}{m.campaign_name ? ` · ${m.campaign_name}` : ""}</div>}
            {m.error && <div className="mt-1 text-xs text-red-300">{m.error}</div>}
          </li>
        ))}
      </ul>
      {data && data.count > 25 && (
        <div className="mt-4 flex items-center justify-end gap-2 text-xs text-wtx-muted">
          <button className="btn-ghost" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Anterior</button>
          <span>{page} / {totalPages}</span>
          <button className="btn-ghost" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Próxima</button>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------- Autorizações */

function ConsentForm({ people, onDone, onCancel }: { people: Person[]; onDone: () => void; onCancel: () => void }) {
  const single = people.length === 1 ? people[0] : null;
  const [email, setEmail] = useState(single?.email_promo ?? true);
  const [sms, setSms] = useState(single?.sms_promo ?? false);
  const [source, setSource] = useState(single?.consent_source ?? "");
  const [error, setError] = useState<unknown>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      const body = { email_promo: email, sms_promo: sms, source };
      if (single) await post(`/messaging/audience/${single.id}/consent/`, body);
      else await post("/messaging/audience/bulk-consent/", { ...body, contacts: people.map((p) => p.id) });
      onDone();
    } catch (err) {
      setError(err);
    }
  }
  return (
    <form onSubmit={submit} className="space-y-3">
      <ErrorBanner error={error} />
      <p className="text-sm text-wtx-muted">{single ? single.name : `${people.length} contatos selecionados`}</p>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={email} onChange={(e) => setEmail(e.target.checked)} /> Aceita receber promoções por e-mail</label>
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={sms} onChange={(e) => setSms(e.target.checked)} /> Aceita receber promoções por SMS</label>
      <Field label="De onde veio a autorização" hint="Obrigatório ao autorizar. Ex.: formulário do site, contrato, evento. Guarde a prova (LGPD).">
        <input className="input" maxLength={200} value={source} onChange={(e) => setSource(e.target.value)} />
      </Field>
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onCancel}>Cancelar</button>
        <button className="btn-primary">Salvar</button>
      </div>
    </form>
  );
}

function SendOne({ person, onDone, onCancel }: { person: Person; onDone: () => void; onCancel: () => void }) {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [template, setTemplate] = useState(0);
  const [kind, setKind] = useState<Kind>("transactional");
  const [error, setError] = useState<unknown>(null);
  const [sent, setSent] = useState(false);
  useEffect(() => { api<Page<Template>>("/messaging/templates/").then((p) => { setTemplates(p.results); if (p.results[0]) setTemplate(p.results[0].id); }).catch(setError); }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    try { await post("/messaging/send/", { template, contact: person.id, kind }); setSent(true); setTimeout(onDone, 900); } catch (err) { setError(err); }
  }
  return (
    <form onSubmit={submit} className="space-y-3">
      <ErrorBanner error={error} />
      <p className="text-sm text-wtx-muted">Para {person.name}</p>
      <Field label="Modelo">
        <select className="input" value={template} onChange={(e) => setTemplate(Number(e.target.value))}>{templates.map((t) => <option key={t.id} value={t.id}>{t.name} ({CHANNEL[t.channel]})</option>)}</select>
      </Field>
      <Field label="Tipo">
        <select className="input" value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
          <option value="transactional">Aviso (confirmação, lembrete…)</option>
          <option value="alert">Alerta</option>
          <option value="promo">Promoção (exige autorização)</option>
        </select>
      </Field>
      {sent && <p role="status" className="text-sm text-green-300">Mensagem na fila de envio.</p>}
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onCancel}>Fechar</button>
        <button className="btn-primary" disabled={!template || sent}>Enviar</button>
      </div>
    </form>
  );
}

function Audience({ canWrite, canSend }: { canWrite: boolean; canSend: boolean }) {
  const [data, setData] = useState<Page<Person> | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(1);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [consentFor, setConsentFor] = useState<Person[] | null>(null);
  const [sendTo, setSendTo] = useState<Person | null>(null);
  const load = useCallback(() => {
    const p = new URLSearchParams({ page: String(page) });
    if (search.trim()) p.set("search", search.trim());
    if (filter) p.set("consent", filter);
    return api<Page<Person>>(`/messaging/audience/?${p}`).then((d) => { setError(null); setData(d); }).catch(setError);
  }, [page, search, filter]);
  useEffect(() => { const t = setTimeout(() => void load(), 250); return () => clearTimeout(t); }, [load]);

  const toggle = (id: number) => setPicked((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const totalPages = data ? Math.max(1, Math.ceil(data.count / 25)) : 1;
  const chosen = data?.results.filter((p) => picked.has(p.id)) ?? [];

  return (
    <div>
      <p className="mb-4 max-w-2xl text-sm text-wtx-muted">Promoções só são enviadas a quem autorizou. Registre aqui a autorização dos seus contatos e de onde ela veio. Quem clicar em “parar de receber” fica bloqueado até você registrar uma nova autorização.</p>
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-[12rem] flex-1 sm:max-w-sm">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-wtx-muted" />
          <input className="input !pl-9" placeholder="Buscar por nome, e-mail ou telefone" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
        </div>
        <select className="input w-auto" aria-label="Autorização" value={filter} onChange={(e) => { setFilter(e.target.value); setPage(1); }}>
          <option value="">Todos</option>
          <option value="email">Aceitam e-mail</option>
          <option value="sms">Aceitam SMS</option>
          <option value="none">Sem autorização</option>
          <option value="unsubscribed">Pediram para sair</option>
        </select>
        {canWrite && <button className="btn-secondary" disabled={chosen.length === 0} onClick={() => setConsentFor(chosen)}>Registrar autorização ({chosen.length})</button>}
      </div>
      <ErrorBanner error={error} />
      {!data && !error && <Spinner />}
      {data && data.results.length === 0 && <Empty>Nenhum contato encontrado. Cadastre contatos em “Clientes”.</Empty>}
      <ul className="space-y-2">
        {data?.results.map((p) => (
          <li key={p.id} className="card flex flex-wrap items-center gap-3 p-3">
            {canWrite && <input type="checkbox" aria-label={`Selecionar ${p.name}`} checked={picked.has(p.id)} onChange={() => toggle(p.id)} />}
            <div className="min-w-0 flex-1">
              <div className="truncate font-medium">{p.name}</div>
              <div className="truncate text-xs text-wtx-muted">{[p.email, p.phone].filter(Boolean).join(" · ") || "Sem e-mail nem telefone"}</div>
            </div>
            <div className="flex flex-wrap gap-1">
              {p.unsubscribed ? <Badge tone="red">Pediu para sair</Badge> : (
                <>
                  <Badge tone={p.email_promo ? "green" : "neutral"}>E-mail {p.email_promo ? "sim" : "não"}</Badge>
                  <Badge tone={p.sms_promo ? "green" : "neutral"}>SMS {p.sms_promo ? "sim" : "não"}</Badge>
                </>
              )}
            </div>
            {canWrite && <button className="btn-ghost !py-1" onClick={() => setConsentFor([p])}>Autorização</button>}
            {canSend && <button className="btn-ghost !py-1" onClick={() => setSendTo(p)}>Enviar mensagem</button>}
          </li>
        ))}
      </ul>
      {data && data.count > 25 && (
        <div className="mt-4 flex items-center justify-end gap-2 text-xs text-wtx-muted">
          <button className="btn-ghost" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Anterior</button>
          <span>{page} / {totalPages}</span>
          <button className="btn-ghost" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Próxima</button>
        </div>
      )}
      {consentFor && <Modal title="Autorização para promoções" onClose={() => setConsentFor(null)}><ConsentForm people={consentFor} onCancel={() => setConsentFor(null)} onDone={() => { setConsentFor(null); setPicked(new Set()); void load(); }} /></Modal>}
      {sendTo && <Modal title="Enviar mensagem" onClose={() => setSendTo(null)}><SendOne person={sendTo} onCancel={() => setSendTo(null)} onDone={() => setSendTo(null)} /></Modal>}
    </div>
  );
}

/* ------------------------------------------------------------------- Página */

export default function Messages() {
  const { user } = useAuth();
  const role = user?.role ?? "viewer";
  const canManage = role === "manager" || role === "admin";
  const canSend = role !== "viewer";
  const [tab, setTab] = useState<Tab>("templates");
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState<unknown>(null);
  const loadStatus = useCallback(() => api<Status>("/messaging/status/").then(setStatus).catch(setError), []);
  useEffect(() => { void loadStatus(); }, [loadStatus]);

  return (
    <div>
      <PageHeader title="Mensagens" subtitle="Envie e-mails e SMS aos seus clientes: avisos, alertas e promoções, com histórico de tudo que saiu." />
      <ErrorBanner error={error} />
      {!status && !error && <Spinner />}
      {status && !status.usage.email.allowed && (
        <Empty icon={Mail}>O envio de mensagens não está incluído no plano atual da sua empresa. Veja os planos em “Meu plano”.</Empty>
      )}
      {status && status.usage.email.allowed && (
        <>
          <Banner status={status} />
          <div role="tablist" className="mb-5 flex gap-1 overflow-x-auto border-b border-wtx-border">
            {TABS.map((t) => (
              <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}
                className={`flex-1 whitespace-nowrap px-2 py-2.5 text-[13px] font-medium sm:flex-none sm:px-4 sm:text-sm ${tab === t.id ? "border-b-2 border-wtx-blue text-wtx-text" : "text-wtx-muted hover:text-wtx-text"}`}>
                {t.label}
              </button>
            ))}
          </div>
          {tab === "templates" && <Templates status={status} canWrite={canManage} />}
          {tab === "campaigns" && <Campaigns canWrite={canManage} onChanged={() => void loadStatus()} />}
          {tab === "history" && <History canWrite={canManage} />}
          {tab === "audience" && <Audience canWrite={canManage} canSend={canSend} />}
        </>
      )}
    </div>
  );
}
