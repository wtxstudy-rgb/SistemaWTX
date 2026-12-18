import {
  Bot,
  BrainCircuit,
  CalendarDays,
  ChartNoAxesCombined,
  Headset,
  LayoutDashboard,
  LibraryBig,
  Mail,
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
  { path: "/ai-chat", label: "Assistente de IA", icon: Bot, phase: 1, description: "Peça tarefas e respostas em linguagem simples." },
  { path: "/ai-control", label: "Controle da IA", icon: BrainCircuit, phase: 1, description: "Escolha os agentes, veja o consumo e os custos." },
  { path: "/crm", label: "Funil de vendas", icon: Kanban, phase: 1, description: "Acompanhe cada negociação em colunas." },
  { path: "/clientes", label: "Clientes", icon: Users, phase: 1, description: "Quem compra e quem pode comprar de você." },
  { path: "/mensagens", label: "Mensagens", icon: Mail, phase: 1, description: "E-mails e SMS para seus clientes: avisos, alertas e promoções." },
  { path: "/atendimento", label: "Atendimento", icon: Headset, phase: 4, description: "Conversas recebidas, inclusive do WhatsApp." },
  { path: "/agendamentos", label: "Agendamentos", icon: CalendarDays, phase: 1, description: "Calendário, serviços e profissionais." },
  { path: "/automacoes", label: "Automações", icon: Workflow, phase: 4, description: "Tarefas repetitivas que rodam com um clique." },
  { path: "/bi", label: "Relatórios", icon: ChartNoAxesCombined, phase: 4, description: "Números do seu negócio em gráficos." },
  { path: "/conhecimento", label: "Base de conhecimento", icon: LibraryBig, phase: 4, description: "Documentos que a IA usa para responder certo." },
  { path: "/integracoes", label: "Integrações", icon: Plug, phase: 4, description: "Conecte o site, o WhatsApp e outros sistemas." },
  { path: "/meu-site", label: "Meu site", icon: Globe, phase: 1, description: "Crie e publique o site da sua empresa." },
  { path: "/configuracoes", label: "Configurações", icon: Settings, phase: 1, description: "Empresa, usuários e preferências." },
  { path: "/plano", label: "Meu plano", icon: WalletCards, phase: 5, description: "Assinatura, tokens e limites da empresa." },
];
