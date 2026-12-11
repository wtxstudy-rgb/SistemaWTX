import {
  Bot,
  BrainCircuit,
  CalendarDays,
  ChartNoAxesCombined,
  Headset,
  LayoutDashboard,
  LibraryBig,
  Globe,
  Plug,
  Settings,
  WalletCards,
  Users,
  Workflow,
  Kanban,
  type LucideIcon,
} from "lucide-react";

export type MenuItem = {
  path: string;
  label: string;
  icon: LucideIcon;
  /** Fase do roadmap em que o módulo é entregue. Fase 1 = disponível agora. */
  phase: number;
  description: string;
};

// Ordem exata definida no Prompt Mestre (seção 11).
export const MENU: MenuItem[] = [
  { path: "/", label: "Visão geral", icon: LayoutDashboard, phase: 1, description: "Resumo da sua empresa na plataforma." },
  { path: "/ai-chat", label: "WTX AI Chat", icon: Bot, phase: 1, description: "Converse com o orquestrador e os agentes de IA." },
  { path: "/ai-control", label: "AI Control Center", icon: BrainCircuit, phase: 1, description: "Agentes, provedores, consumo de tokens e custos." },
  { path: "/crm", label: "CRM", icon: Kanban, phase: 1, description: "Funil comercial em quadro Kanban." },
  { path: "/clientes", label: "Clientes", icon: Users, phase: 1, description: "Cadastro de clientes e potenciais clientes." },
  { path: "/atendimento", label: "Atendimento", icon: Headset, phase: 4, description: "Conversas recebidas, estados e fila do WhatsApp." },
  { path: "/agendamentos", label: "Agendamentos", icon: CalendarDays, phase: 1, description: "Calendário, serviços e profissionais." },
  { path: "/automacoes", label: "Automações", icon: Workflow, phase: 4, description: "Regras allowlisted com execução manual auditável." },
  { path: "/bi", label: "Business Intelligence", icon: ChartNoAxesCombined, phase: 4, description: "Indicadores agregados dos dados da empresa." },
  { path: "/conhecimento", label: "Base de conhecimento", icon: LibraryBig, phase: 4, description: "Documentos e busca textual com citações." },
  { path: "/integracoes", label: "Integrações", icon: Plug, phase: 4, description: "Assistente do site, WhatsApp e webhooks." },
  { path: "/meu-site", label: "Meu site", icon: Globe, phase: 1, description: "Crie e publique o site da sua empresa." },
  { path: "/configuracoes", label: "Configurações", icon: Settings, phase: 1, description: "Empresa, usuários e preferências." },
  { path: "/plano", label: "Plano e limites", icon: WalletCards, phase: 5, description: "Assinatura, consumo e limites da empresa." },
];
