import { Trash2 } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { brl, errorMessage } from "../format";
import { WEEKDAYS, type Professional, type Service, type WorkingHours } from "../types";
import { Badge, ErrorBanner, Modal } from "./ui";

type Tab = "services" | "professionals";

const hhmm = (t: string) => t.slice(0, 5);

export default function SchedulingConfig({ onClose }: { onClose: () => void }) {
  const [tab, setTab] = useState<Tab>("services");
  const [services, setServices] = useState<Service[]>([]);
  const [professionals, setProfessionals] = useState<Professional[]>([]);
  const [hours, setHours] = useState<WorkingHours[]>([]);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    try {
      const [s, p, h] = await Promise.all([
        api<Service[]>("/scheduling/services/"),
        api<Professional[]>("/scheduling/professionals/"),
        api<WorkingHours[]>("/scheduling/working-hours/"),
      ]);
      setServices(s);
      setProfessionals(p);
      setHours(h);
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function call(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(new Error(errorMessage(e)));
    }
    await load();
  }

  // --- serviços ---
  const [svc, setSvc] = useState({ name: "", duration_minutes: "30", price: "0" });
  const addService = (e: FormEvent) => {
    e.preventDefault();
    void call(async () => {
      await api("/scheduling/services/", { method: "POST", body: JSON.stringify({ ...svc, duration_minutes: Number(svc.duration_minutes) }) });
      setSvc({ name: "", duration_minutes: "30", price: "0" });
    });
  };
  const toggleService = (s: Service) =>
    call(() => api(`/scheduling/services/${s.id}/`, { method: "PATCH", body: JSON.stringify({ is_active: !s.is_active }) }));

  // --- profissionais ---
  const [proName, setProName] = useState("");
  const [openPro, setOpenPro] = useState<number | null>(null);
  const addProfessional = (e: FormEvent) => {
    e.preventDefault();
    void call(async () => {
      await api("/scheduling/professionals/", { method: "POST", body: JSON.stringify({ name: proName }) });
      setProName("");
    });
  };
  const toggleProfessional = (p: Professional) =>
    call(() => api(`/scheduling/professionals/${p.id}/`, { method: "PATCH", body: JSON.stringify({ is_active: !p.is_active }) }));
  const toggleLink = (p: Professional, serviceId: number) => {
    const next = p.services.includes(serviceId) ? p.services.filter((id) => id !== serviceId) : [...p.services, serviceId];
    return call(() => api(`/scheduling/professionals/${p.id}/`, { method: "PATCH", body: JSON.stringify({ services: next }) }));
  };

  // --- jornada ---
  const [block, setBlock] = useState({ weekday: "0", start_time: "09:00", end_time: "18:00" });
  const addBlock = (e: FormEvent, professional: number) => {
    e.preventDefault();
    void call(() =>
      api("/scheduling/working-hours/", { method: "POST", body: JSON.stringify({ professional, ...block, weekday: Number(block.weekday) }) }),
    );
  };
  const removeBlock = (h: WorkingHours) => call(() => api(`/scheduling/working-hours/${h.id}/`, { method: "DELETE" }));

  return (
    <Modal title="Configurar agenda" onClose={onClose}>
      <div className="mb-4 flex gap-1 rounded-lg border border-wtx-border p-0.5" role="tablist">
        {([["services", "Serviços"], ["professionals", "Profissionais e jornada"]] as const).map(([value, label]) => (
          <button
            key={value}
            role="tab"
            aria-selected={tab === value}
            onClick={() => setTab(value)}
            className={`flex-1 rounded-md px-3 py-1.5 text-xs transition-colors ${tab === value ? "bg-wtx-raised text-white" : "text-wtx-muted"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <ErrorBanner error={error} />

      {tab === "services" && (
        <div className="space-y-4">
          <form onSubmit={addService} className="grid gap-2 sm:grid-cols-[1fr_5rem_6rem_auto]">
            <input className="input" placeholder="Nome do serviço" value={svc.name} onChange={(e) => setSvc({ ...svc, name: e.target.value })} required />
            <input className="input" type="number" min="5" step="5" value={svc.duration_minutes} onChange={(e) => setSvc({ ...svc, duration_minutes: e.target.value })} aria-label="Duração em minutos" title="Duração (min)" required />
            <input className="input" type="number" min="0" step="0.01" value={svc.price} onChange={(e) => setSvc({ ...svc, price: e.target.value })} aria-label="Preço" title="Preço (R$)" />
            <button className="btn-primary">Adicionar</button>
          </form>
          {services.length === 0 && <p className="text-sm text-wtx-muted">Nenhum serviço cadastrado.</p>}
          <ul className="divide-y divide-wtx-border rounded-lg border border-wtx-border">
            {services.map((s) => (
              <li key={s.id} className="flex items-center gap-3 p-3 text-sm">
                <div className="min-w-0 flex-1">
                  <div className={`truncate font-medium ${s.is_active ? "" : "text-wtx-muted line-through"}`}>{s.name}</div>
                  <div className="text-xs text-wtx-muted">{s.duration_minutes} min · {brl(s.price)}</div>
                </div>
                <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => void toggleService(s)}>{s.is_active ? "Desativar" : "Reativar"}</button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {tab === "professionals" && (
        <div className="space-y-4">
          <form onSubmit={addProfessional} className="flex gap-2">
            <input className="input" placeholder="Nome do profissional" value={proName} onChange={(e) => setProName(e.target.value)} required />
            <button className="btn-primary">Adicionar</button>
          </form>
          {professionals.length === 0 && <p className="text-sm text-wtx-muted">Nenhum profissional cadastrado.</p>}
          <ul className="space-y-2">
            {professionals.map((p) => {
              const mine = hours.filter((h) => h.professional === p.id);
              const open = openPro === p.id;
              return (
                <li key={p.id} className="rounded-lg border border-wtx-border">
                  <div className="flex items-center gap-3 p-3 text-sm">
                    <button className="min-w-0 flex-1 text-left" onClick={() => setOpenPro(open ? null : p.id)} aria-expanded={open}>
                      <div className={`truncate font-medium ${p.is_active ? "" : "text-wtx-muted line-through"}`}>{p.name}</div>
                      <div className="text-xs text-wtx-muted">{p.services.length} serviço(s) · {mine.length} bloco(s) de jornada</div>
                    </button>
                    <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => void toggleProfessional(p)}>{p.is_active ? "Desativar" : "Reativar"}</button>
                  </div>
                  {open && (
                    <div className="space-y-4 border-t border-wtx-border p-3">
                      <div>
                        <div className="mb-1.5 text-xs text-wtx-muted">Serviços que realiza</div>
                        {services.length === 0 ? (
                          <p className="text-xs text-wtx-muted">Cadastre serviços primeiro.</p>
                        ) : (
                          <div className="flex flex-wrap gap-1.5">
                            {services.map((s) => (
                              <button
                                key={s.id}
                                onClick={() => void toggleLink(p, s.id)}
                                className={`rounded-md border px-2.5 py-1 text-xs transition-colors ${p.services.includes(s.id) ? "border-wtx-blue bg-wtx-blue/15 text-white" : "border-wtx-border text-wtx-muted"}`}
                              >
                                {s.name}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                      <div>
                        <div className="mb-1.5 text-xs text-wtx-muted">Jornada (vários blocos no mesmo dia permitem intervalos)</div>
                        {mine.length === 0 && <p className="mb-2 text-xs text-amber-300">Sem jornada, este profissional não aparece com horários livres.</p>}
                        <ul className="mb-2 space-y-1">
                          {mine.map((h) => (
                            <li key={h.id} className="flex items-center gap-2 text-sm">
                              <Badge>{WEEKDAYS[h.weekday]}</Badge>
                              <span className="tabular-nums">{hhmm(h.start_time)} – {hhmm(h.end_time)}</span>
                              <button className="btn-ghost ml-auto !p-1" onClick={() => void removeBlock(h)} aria-label="Remover bloco"><Trash2 size={14} /></button>
                            </li>
                          ))}
                        </ul>
                        <form onSubmit={(e) => addBlock(e, p.id)} className="flex flex-wrap gap-2">
                          <select className="input w-auto" value={block.weekday} onChange={(e) => setBlock({ ...block, weekday: e.target.value })} aria-label="Dia da semana">
                            {WEEKDAYS.map((d, i) => (
                              <option key={d} value={i}>{d}</option>
                            ))}
                          </select>
                          <input className="input w-auto" type="time" value={block.start_time} onChange={(e) => setBlock({ ...block, start_time: e.target.value })} aria-label="Início" required />
                          <input className="input w-auto" type="time" value={block.end_time} onChange={(e) => setBlock({ ...block, end_time: e.target.value })} aria-label="Fim" required />
                          <button className="btn-primary">Adicionar bloco</button>
                        </form>
                      </div>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </Modal>
  );
}
