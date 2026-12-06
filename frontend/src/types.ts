export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };

export type Stage = "new" | "first_contact" | "negotiating" | "proposal_sent" | "won" | "lost";
export type Kind = "lead" | "customer";

export const STAGES: { value: Stage; label: string }[] = [
  { value: "new", label: "Novo contato" },
  { value: "first_contact", label: "Primeiro atendimento" },
  { value: "negotiating", label: "Em negociação" },
  { value: "proposal_sent", label: "Proposta enviada" },
  { value: "won", label: "Venda concluída" },
  { value: "lost", label: "Perdido" },
];

export const ORIGINS = [
  { value: "website", label: "Site" },
  { value: "whatsapp", label: "WhatsApp" },
  { value: "referral", label: "Indicação" },
  { value: "social", label: "Redes sociais" },
  { value: "phone", label: "Telefone" },
  { value: "event", label: "Evento" },
  { value: "other", label: "Outro" },
];

export const INTERACTION_TYPES = [
  { value: "note", label: "Anotação" },
  { value: "call", label: "Ligação" },
  { value: "email", label: "E-mail" },
  { value: "meeting", label: "Reunião" },
  { value: "whatsapp", label: "WhatsApp" },
  { value: "other", label: "Outro" },
];

export type Contact = {
  id: number;
  name: string;
  email: string;
  phone: string;
  kind: Kind;
  origin: string;
  stage: Stage;
  deal_value: string;
  responsible: number | null;
  responsible_name: string | null;
  notes: string;
  lost_reason: string;
  stage_changed_at: string;
  won_at: string | null;
  created_at: string;
};

export type Interaction = {
  id: number;
  contact: number;
  type: string;
  content: string;
  author_name: string | null;
  created_at: string;
};

export type Task = {
  id: number;
  contact: number;
  contact_name: string;
  title: string;
  due_date: string | null;
  done: boolean;
  created_at: string;
};

export type BoardColumn = { stage: Stage; label: string; count: number; total_value: string; contacts: Contact[] };
export type Board = { columns: BoardColumn[]; limit_per_stage: number };

export type Service = { id: number; name: string; duration_minutes: number; price: string; is_active: boolean };
export type Professional = { id: number; name: string; email: string; phone: string; services: number[]; is_active: boolean };
export type WorkingHours = { id: number; professional: number; weekday: number; start_time: string; end_time: string };

export type AppointmentStatus = "scheduled" | "confirmed" | "canceled" | "completed" | "no_show";
export type Appointment = {
  id: number;
  contact: number | null;
  contact_name: string | null;
  service: number;
  service_name: string;
  professional: number;
  professional_name: string;
  start: string;
  end: string;
  status: AppointmentStatus;
  notes: string;
  cancel_reason: string;
};

export const APPOINTMENT_STATUS: Record<AppointmentStatus, string> = {
  scheduled: "Agendado",
  confirmed: "Confirmado",
  canceled: "Cancelado",
  completed: "Concluído",
  no_show: "Não compareceu",
};

export const WEEKDAYS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];

export type Dashboard = {
  period: { days: number; start: string; end: string };
  kpis: {
    total_customers: number;
    total_contacts: number;
    new_leads: number;
    sales: number;
    revenue: string;
    appointments: number;
    upcoming_appointments: number;
    conversion_rate: number | null;
    support_conversations: number | null;
  };
  series: { date: string; new_leads: number; sales: number }[];
  pipeline: { stage: Stage; label: string; count: number; value: string }[];
  recent_activity: { type: string; label: string; contact: string; contact_id: number; text: string; at: string }[];
};
