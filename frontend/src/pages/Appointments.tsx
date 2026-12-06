import { CalendarPlus, ChevronLeft, ChevronRight, Settings2 } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import SchedulingConfig from "../components/SchedulingConfig";
import { Badge, Empty, ErrorBanner, Field, Modal, PageHeader, Spinner } from "../components/ui";
import { addDays, errorMessage, timeBR, toISODate } from "../format";
import { APPOINTMENT_STATUS, type Appointment, type AppointmentStatus, type Contact, type Page, type Professional, type Service } from "../types";

type Availability = { professionals: { professional: number; professional_name: string; slots: string[] }[] };

const TONE: Record<AppointmentStatus, "blue" | "green" | "red" | "amber" | "neutral"> = {
  scheduled: "blue",
  confirmed: "green",
  canceled: "red",
  completed: "neutral",
  no_show: "amber",
};

function BookingForm({ day, services, onDone, onCancel }: { day: string; services: Service[]; onDone: () => void; onCancel: () => void }) {
  const [date, setDate] = useState(day);
  const [service, setService] = useState(services.find((s) => s.is_active)?.id ?? 0);
  const [avail, setAvail] = useState<Availability | null>(null);
  const [slot, setSlot] = useState<{ professional: number; start: string } | null>(null);
  const [contactSearch, setContactSearch] = useState("");
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [contact, setContact] = useState<Contact | null>(null);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!service) return;
    setSlot(null);
    setAvail(null);
    api<Availability>(`/scheduling/availability/?service=${service}&date=${date}`)
      .then(setAvail)
      .catch((e) => setError(errorMessage(e)));
  }, [service, date]);

  useEffect(() => {
    if (contactSearch.trim().length < 2) {
      setContacts([]);
      return;
    }
    const t = setTimeout(() => {
      api<Page<Contact>>(`/crm/contacts/?search=${encodeURIComponent(contactSearch.trim())}`)
        .then((p) => setContacts(p.results.slice(0, 5)))
        .catch(() => setContacts([]));
    }, 250);
    return () => clearTimeout(t);
  }, [contactSearch]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!slot) return;
    setBusy(true);
    setError(null);
    try {
      await api("/scheduling/appointments/", {
        method: "POST",
        body: JSON.stringify({ service, professional: slot.professional, start: slot.start, contact: contact?.id ?? null, notes }),
      });
      onDone();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Serviço">
          <select className="input" value={service} onChange={(e) => setService(Number(e.target.value))}>
            {services.filter((s) => s.is_active).map((s) => (
              <option key={s.id} value={s.id}>{s.name} ({s.duration_minutes} min)</option>
            ))}
          </select>
        </Field>
        <Field label="Data">
          <input className="input" type="date" value={date} onChange={(e) => setDate(e.target.value)} min={toISODate(new Date())} required />
        </Field>
      </div>

      <div>
        <div className="mb-1.5 text-xs text-wtx-muted">Horários disponíveis</div>
        {!avail && !error && <Spinner />}
        {avail && avail.professionals.length === 0 && <p className="text-sm text-wtx-muted">Nenhum profissional ativo realiza este serviço.</p>}
        {avail?.professionals.map((p) => (
          <div key={p.professional} className="mb-3">
            <div className="mb-1 text-sm font-medium">{p.professional_name}</div>
            {p.slots.length === 0 ? (
              <p className="text-xs text-wtx-muted">Sem horários livres neste dia.</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {p.slots.map((s) => {
                  const active = slot?.start === s && slot.professional === p.professional;
                  return (
                    <button
                      key={s}
                      type="button"
                      onClick={() => setSlot({ professional: p.professional, start: s })}
                      className={`rounded-md border px-2.5 py-1 text-xs tabular-nums transition-colors ${active ? "border-wtx-blue bg-wtx-blue text-white" : "border-wtx-border text-wtx-muted hover:border-wtx-blue/60 hover:text-wtx-text"}`}
                    >
                      {timeBR(s)}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        ))}
      </div>

      <Field label="Cliente (opcional)">
        {contact ? (
          <div className="flex items-center justify-between rounded-lg border border-wtx-border px-3 py-2 text-sm">
            {contact.name}
            <button type="button" className="text-xs text-wtx-muted hover:text-wtx-text" onClick={() => setContact(null)}>trocar</button>
          </div>
        ) : (
          <>
            <input className="input" placeholder="Buscar contato por nome, e-mail ou telefone" value={contactSearch} onChange={(e) => setContactSearch(e.target.value)} />
            {contacts.length > 0 && (
              <ul className="mt-1 divide-y divide-wtx-border rounded-lg border border-wtx-border">
                {contacts.map((c) => (
                  <li key={c.id}>
                    <button type="button" className="w-full px-3 py-2 text-left text-sm hover:bg-wtx-raised" onClick={() => { setContact(c); setContacts([]); setContactSearch(""); }}>
                      {c.name} <span className="text-xs text-wtx-muted">{c.email || c.phone}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </Field>
      <Field label="Observações">
        <textarea className="input min-h-16" value={notes} onChange={(e) => setNotes(e.target.value)} />
      </Field>

      {error && <div role="alert" className="rounded-lg border border-wtx-danger/40 bg-wtx-danger/10 px-3 py-2 text-sm text-red-300">{error}</div>}
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-ghost" onClick={onCancel}>Cancelar</button>
        <button className="btn-primary" disabled={!slot || busy}>Agendar</button>
      </div>
    </form>
  );
}

export default function Appointments() {
  const { user } = useAuth();
  const canWrite = user?.role !== "viewer";
  const canConfigure = user?.role === "admin" || user?.role === "manager";
  const [day, setDay] = useState(toISODate(new Date()));
  const [items, setItems] = useState<Appointment[] | null>(null);
  const [services, setServices] = useState<Service[]>([]);
  const [professionals, setProfessionals] = useState<Professional[]>([]);
  const [professionalFilter, setProfessionalFilter] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [booking, setBooking] = useState(false);
  const [configuring, setConfiguring] = useState(false);
  const [canceling, setCanceling] = useState<Appointment | null>(null);
  const [reason, setReason] = useState("");

  const loadConfig = useCallback(async () => {
    try {
      const [s, p] = await Promise.all([api<Service[]>("/scheduling/services/"), api<Professional[]>("/scheduling/professionals/")]);
      setServices(s);
      setProfessionals(p);
    } catch (e) {
      setError(e);
    }
  }, []);

  const loadDay = useCallback(async () => {
    try {
      setError(null);
      const params = new URLSearchParams({ date: day });
      if (professionalFilter) params.set("professional", professionalFilter);
      const page = await api<Page<Appointment>>(`/scheduling/appointments/?${params}`);
      setItems(page.results);
    } catch (e) {
      setError(e);
    }
  }, [day, professionalFilter]);

  useEffect(() => {
    void loadConfig();
  }, [loadConfig]);
  useEffect(() => {
    setItems(null);
    void loadDay();
  }, [loadDay]);

  async function setStatus(a: Appointment, status: string, cancel_reason = "") {
    try {
      await api(`/scheduling/appointments/${a.id}/status/`, { method: "POST", body: JSON.stringify({ status, cancel_reason }) });
      setError(null);
    } catch (e) {
      setError(new Error(errorMessage(e)));
    }
    await loadDay();
  }

  const isToday = day === toISODate(new Date());
  const label = new Date(`${day}T12:00:00`).toLocaleDateString("pt-BR", { weekday: "long", day: "2-digit", month: "long" });
  const hasServices = services.some((s) => s.is_active);

  return (
    <div>
      <PageHeader
        title="Agendamentos"
        subtitle="Agenda por profissional, com horários calculados a partir da jornada e dos agendamentos existentes."
        actions={
          <>
            {canConfigure && (
              <button className="btn-ghost border border-wtx-border" onClick={() => setConfiguring(true)}>
                <Settings2 size={16} /> Configurar
              </button>
            )}
            {canWrite && (
              <button className="btn-primary" onClick={() => setBooking(true)} disabled={!hasServices}>
                <CalendarPlus size={16} /> Novo agendamento
              </button>
            )}
          </>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1">
          <button className="btn-ghost !p-2" onClick={() => setDay(addDays(day, -1))} aria-label="Dia anterior"><ChevronLeft size={18} /></button>
          <input className="input w-auto" type="date" value={day} onChange={(e) => e.target.value && setDay(e.target.value)} aria-label="Data" />
          <button className="btn-ghost !p-2" onClick={() => setDay(addDays(day, 1))} aria-label="Próximo dia"><ChevronRight size={18} /></button>
        </div>
        {!isToday && <button className="btn-ghost" onClick={() => setDay(toISODate(new Date()))}>Hoje</button>}
        <select className="input w-auto sm:ml-auto" value={professionalFilter} onChange={(e) => setProfessionalFilter(e.target.value)} aria-label="Profissional">
          <option value="">Todos os profissionais</option>
          {professionals.map((p) => (
            <option key={p.id} value={p.id}>{p.name}</option>
          ))}
        </select>
      </div>
      <div className="mb-3 text-sm text-wtx-muted first-letter:uppercase">{label}</div>

      <ErrorBanner error={error} />
      {!items && !error && <Spinner />}
      {items && items.length === 0 && (
        <Empty>
          {!hasServices
            ? canConfigure
              ? "Comece cadastrando serviços, profissionais e jornadas em Configurar."
              : "Ainda não há serviços cadastrados. Peça a um gerente para configurá-los."
            : "Nenhum agendamento neste dia."}
        </Empty>
      )}

      {items && items.length > 0 && (
        <ul className="space-y-2">
          {items.map((a) => {
            const active = a.status === "scheduled" || a.status === "confirmed";
            const started = new Date(a.start) <= new Date();
            return (
              <li key={a.id} className="card flex flex-wrap items-center gap-x-4 gap-y-2 p-4">
                <div className="w-24 shrink-0 tabular-nums">
                  <div className="text-sm font-semibold">{timeBR(a.start)}</div>
                  <div className="text-xs text-wtx-muted">até {timeBR(a.end)}</div>
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium">{a.service_name} · {a.contact_name ?? "Sem cliente vinculado"}</div>
                  <div className="truncate text-xs text-wtx-muted">
                    {a.professional_name}
                    {a.cancel_reason && ` · Motivo: ${a.cancel_reason}`}
                  </div>
                </div>
                <Badge tone={TONE[a.status]}>{APPOINTMENT_STATUS[a.status]}</Badge>
                {canWrite && active && (
                  <div className="flex flex-wrap gap-1">
                    {a.status === "scheduled" && <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => void setStatus(a, "confirmed")}>Confirmar</button>}
                    {started && <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => void setStatus(a, "completed")}>Concluir</button>}
                    {started && <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => void setStatus(a, "no_show")}>Faltou</button>}
                    <button className="btn-ghost !px-2 !py-1 text-xs hover:!text-red-300" onClick={() => { setCanceling(a); setReason(""); }}>Cancelar</button>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {booking && (
        <Modal title="Novo agendamento" onClose={() => setBooking(false)}>
          <BookingForm
            day={day < toISODate(new Date()) ? toISODate(new Date()) : day}
            services={services}
            onCancel={() => setBooking(false)}
            onDone={() => {
              setBooking(false);
              void loadDay();
            }}
          />
        </Modal>
      )}

      {canceling && (
        <Modal title="Cancelar agendamento" onClose={() => setCanceling(null)}>
          <form
            className="space-y-3"
            onSubmit={(e: FormEvent) => {
              e.preventDefault();
              const target = canceling;
              setCanceling(null);
              void setStatus(target, "canceled", reason);
            }}
          >
            <Field label="Motivo (opcional)">
              <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={255} autoFocus />
            </Field>
            <div className="flex justify-end gap-2">
              <button type="button" className="btn-ghost" onClick={() => setCanceling(null)}>Voltar</button>
              <button className="btn-primary">Cancelar agendamento</button>
            </div>
          </form>
        </Modal>
      )}

      {configuring && (
        <SchedulingConfig
          onClose={() => {
            setConfiguring(false);
            void loadConfig();
          }}
        />
      )}
    </div>
  );
}
