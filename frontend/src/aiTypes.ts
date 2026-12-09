export type Mode = "quick" | "collaborative" | "specialist" | "deep";
export type ExecStatus = "queued" | "running" | "completed" | "failed" | "canceled";

export type Conversation = { id: number; title: string; created_at: string; updated_at: string };
export type Message = {
  id: number;
  role: "user" | "assistant";
  content: string;
  attachments: { name: string; chars: number }[];
  execution: number | null;
  created_at: string;
};
export type ConversationDetail = Conversation & { messages: Message[]; active_execution: number | null };

export type Run = {
  id: number;
  agent: string;
  agent_name: string;
  phase: "quick" | "plan" | "work" | "review" | "draft" | "final";
  step: number;
  task: string | null;
  inputs_from: string[];
  status: "completed" | "failed" | "running";
  provider: string;
  model: string;
  fallback_from: string[];
  input_tokens: number;
  output_tokens: number;
  cost_usd: string;
  cost_known: boolean;
  duration_ms: number;
  output: string | null;
  error: string;
};

export type Execution = {
  id: number;
  conversation: number;
  mode: Mode;
  specialist_agent: string;
  status: ExecStatus;
  cancel_requested: boolean;
  error: string;
  plan_source: string;
  total_input_tokens: number;
  total_output_tokens: number;
  total_cost_usd: string;
  duration_ms: number | null;
  user_email: string;
  question: string | null;
  answer: Message | null;
  runs: Run[];
  created_at: string;
};

export type ActivityItem = Omit<Execution, "runs" | "answer"> & { agents: string[] };

export type Agent = {
  code: string;
  name: string;
  role: string;
  is_enabled: boolean;
  can_collaborate: boolean;
  provider?: string;
  model?: string;
  extra_instructions?: string;
};

export type Provider = {
  code: string;
  label: string;
  default_model: string;
  needs_key: boolean;
  configured: boolean;
  is_enabled: boolean;
  key_hint: string;
  model: string;
  custom_model?: boolean;
  priority: number;
  last_status: string;
  last_error: string;
  last_checked_at: string | null;
  input_price_per_mtok: string | null;
  output_price_per_mtok: string | null;
  simulated: boolean;
};

export type AISettings = { share_business_data: boolean; max_agents_per_run: number; monthly_cost_limit_usd: string | null };

export type Usage = {
  month: {
    tokens: number;
    input_tokens: number;
    output_tokens: number;
    cost_usd: string;
    calls: number;
    calls_without_price: number;
    token_limit: number;
    cost_limit_usd: string | null;
  };
  executions: Record<string, number>;
  by_provider: { provider: string; calls: number; tokens: number; cost_usd: string }[];
  by_agent: { agent: string; calls: number; tokens: number; cost_usd: string }[];
  daily: { date: string; tokens: number; cost_usd: string }[];
  cost_is_estimate: boolean;
};

export const MODE_LABEL: Record<Mode, string> = {
  quick: "Resposta rápida",
  collaborative: "Colaborativo",
  specialist: "Especialista",
  deep: "Análise profunda",
};

export const PHASE_LABEL: Record<Run["phase"], string> = {
  quick: "Resposta",
  plan: "Planejamento",
  work: "Análise",
  review: "Revisão",
  draft: "Rascunho",
  final: "Consolidação",
};

export const STATUS_LABEL: Record<ExecStatus, string> = {
  queued: "Na fila",
  running: "Processando",
  completed: "Concluída",
  failed: "Falhou",
  canceled: "Interrompida",
};

/** "WTX MASTER" vira "WTX Master" na tela; o nome salvo e usado nos prompts não muda. */
export const agentLabel = (name: string) =>
  name.replace(/\b([A-Za-zÀ-ÿ]{2,})\b/g, (w) => (w === "WTX" || w !== w.toUpperCase() ? w : w[0] + w.slice(1).toLowerCase()));
