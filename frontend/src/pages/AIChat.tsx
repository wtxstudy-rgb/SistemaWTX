import { Bot, Download, FileText, Globe, KeyRound, Loader2, Paperclip, Plus, Send, Square, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import {
  agentLabel, MODE_LABEL, STATUS_LABEL, type Agent, type Conversation, type ConversationDetail, type Execution, type Message, type Mode,
} from "../aiTypes";
import ExecutionFlow from "../components/ExecutionFlow";
import Markdown from "../components/Markdown";
import { Badge, ErrorBanner, PageHeader, Spinner } from "../components/ui";

type Page<T> = { results: T[] };
type Attachment = { name: string; text: string };

/** A resposta parece um site em HTML (a IA devolveu a página inteira)? Então oferecemos levá-la ao Meu site. */
const looksLikeSite = (text: string) => /<!doctype html|<html[\s>]/i.test(text);

const MAX_FILE_CHARS = 30_000;
const ACTIVE = ["queued", "running"];
type AIStatus = { ready: boolean; providers: number; simulated: boolean };

const STARTERS = [
  "O que devo priorizar no funil de vendas esta semana?",
  "Escreva uma mensagem de retorno para um cliente que parou de responder.",
  "Quais cuidados de segurança preciso ter no atendimento por WhatsApp?",
  "Monte um plano simples para lançar um serviço novo no próximo mês.",
];

function exportMarkdown(title: string, messages: Message[]) {
  const lines = [`# ${title}`, ""];
  for (const m of messages) {
    lines.push(`## ${m.role === "user" ? "Você" : "WTX Intelligence"} — ${new Date(m.created_at).toLocaleString("pt-BR")}`, "", m.content, "");
  }
  const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: `${title.replace(/[^\p{L}\p{N} _-]/gu, "").slice(0, 50) || "conversa"}.md` });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function AIChat() {
  const { user } = useAuth();
  const [aiStatus, setAiStatus] = useState<AIStatus | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [current, setCurrent] = useState<ConversationDetail | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [plan, setPlan] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const navigate = useNavigate();
  const [savingSite, setSavingSite] = useState<number | null>(null);

  const [text, setText] = useState("");
  const [mode, setMode] = useState<Mode>("quick");
  const [agent, setAgent] = useState("analyst");
  const [files, setFiles] = useState<Attachment[]>([]);
  const [sending, setSending] = useState(false);
  const [execution, setExecution] = useState<Execution | null>(null);
  const [showFlow, setShowFlow] = useState<number | null>(null);
  const [flows, setFlows] = useState<Record<number, Execution>>({});
  const bottom = useRef<HTMLDivElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const multi = plan === "enterprise";
  const specialists = agents.filter((a) => a.is_enabled && !["master", "reviewer"].includes(a.code));

  const loadList = useCallback(async () => {
    const data = await api<Page<Conversation>>("/ai/conversations/");
    setConversations(data.results);
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const [, ag, ctx, st] = await Promise.all([
          loadList(),
          api<Agent[]>("/ai/agents/"),
          api<{ plan: string | null }>("/core/context/"),
          api<AIStatus>("/ai/status/").catch(() => null),
        ]);
        setAgents(ag);
        setAiStatus(st);
        setPlan(ctx.plan);
      } catch (e) {
        setError(e);
      } finally {
        setLoading(false);
      }
    })();
  }, [loadList]);

  useEffect(() => {
    if (specialists.length && !specialists.some((a) => a.code === agent)) setAgent(specialists[0].code);
  }, [specialists, agent]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [current?.messages.length, execution?.status]);

  const open = useCallback(async (id: number) => {
    setError(null);
    setShowFlow(null);
    try {
      const data = await api<ConversationDetail>(`/ai/conversations/${id}/`);
      setCurrent(data);
      setExecution(null);
      if (data.active_execution) setExecution(await api<Execution>(`/ai/executions/${data.active_execution}/`));
    } catch (e) {
      setError(e);
    }
  }, []);

  // Acompanha a execução em andamento (a IA roda em segundo plano no servidor).
  const executionId = execution?.id;
  const running = !!execution && ACTIVE.includes(execution.status);
  useEffect(() => {
    if (!executionId || !running) return;
    const timer = setInterval(async () => {
      try {
        const ex = await api<Execution>(`/ai/executions/${executionId}/`);
        setExecution(ex);
        if (!ACTIVE.includes(ex.status)) {
          setFlows((f) => ({ ...f, [ex.id]: ex }));
          const detail = await api<ConversationDetail>(`/ai/conversations/${ex.conversation}/`);
          setCurrent(detail);
          void loadList();
        }
      } catch (e) {
        setError(e);
      }
    }, 1500);
    return () => clearInterval(timer);
  }, [executionId, running, loadList]);

  async function saveToSite(messageId: number, content: string) {
    if (!confirm("Isto cria um novo rascunho em Meu site e substitui o rascunho atual (nada é publicado). Continuar?")) return;
    setSavingSite(messageId);
    setError(null);
    try {
      await api("/sites/site/from-chat/", { method: "POST", body: JSON.stringify({ content }) });
      navigate("/meu-site");
    } catch (err) {
      setError(err);
    } finally {
      setSavingSite(null);
    }
  }

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!text.trim() || sending || running || aiStatus?.ready === false) return;
    setSending(true);
    setError(null);
    try {
      const res = await api<{ conversation: Conversation; message: Message; execution: { id: number } }>("/ai/chat/", {
        method: "POST",
        body: JSON.stringify({
          content: text.trim(),
          conversation: current?.id ?? null,
          mode,
          agent: mode === "specialist" ? agent : "",
          attachments: files,
        }),
      });
      setText("");
      setFiles([]);
      const detail = await api<ConversationDetail>(`/ai/conversations/${res.conversation.id}/`);
      setCurrent(detail);
      setExecution(await api<Execution>(`/ai/executions/${res.execution.id}/`));
      void loadList();
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error("Erro ao enviar a mensagem."));
    } finally {
      setSending(false);
    }
  }

  async function stop() {
    if (!execution) return;
    try {
      await api(`/ai/executions/${execution.id}/cancel/`, { method: "POST" });
      setExecution(await api<Execution>(`/ai/executions/${execution.id}/`));
    } catch (e) {
      setError(e);
    }
  }

  async function remove(c: Conversation) {
    if (!confirm(`Excluir a conversa "${c.title}"?`)) return;
    try {
      await api(`/ai/conversations/${c.id}/`, { method: "DELETE" });
      if (current?.id === c.id) setCurrent(null);
      await loadList();
    } catch (e) {
      setError(e);
    }
  }

  async function onFiles(list: FileList | null) {
    if (!list) return;
    const added: Attachment[] = [];
    for (const f of Array.from(list)) {
      if (!/\.(txt|md|csv|json|log)$/i.test(f.name)) {
        setError(new Error(`"${f.name}": só arquivos de texto (.txt, .md, .csv, .json, .log) são aceitos por enquanto.`));
        continue;
      }
      const content = await f.text();
      if (!content.trim()) continue;
      if (content.length > MAX_FILE_CHARS) setError(new Error(`"${f.name}" é grande; apenas os primeiros ${MAX_FILE_CHARS.toLocaleString("pt-BR")} caracteres serão enviados.`));
      added.push({ name: f.name, text: content.slice(0, MAX_FILE_CHARS) });
    }
    setFiles((cur) => [...cur, ...added].slice(0, 3));
    if (fileInput.current) fileInput.current.value = "";
  }

  async function toggleFlow(executionId: number | null) {
    if (!executionId) return;
    if (showFlow === executionId) return setShowFlow(null);
    setShowFlow(executionId);
    if (!flows[executionId]) {
      try {
        const ex = await api<Execution>(`/ai/executions/${executionId}/`);
        setFlows((f) => ({ ...f, [executionId]: ex }));
      } catch (e) {
        setError(e);
      }
    }
  }

  if (loading) return <Spinner />;

  const blocked = aiStatus?.ready === false;
  const canConfigure = user?.role === "admin";

  return (
    <div className="flex h-[calc(100dvh-9rem)] min-h-[480px] flex-col lg:h-[calc(100dvh-7.5rem)]">
      <PageHeader
        title="Assistente de IA"
        subtitle="Os agentes analisam e sugerem. Nada no seu negócio é alterado sem você."
        actions={
          <>
            <button className="btn-ghost" onClick={() => { setCurrent(null); setExecution(null); }}>
              <Plus size={16} /> Nova conversa
            </button>
            {current && current.messages.length > 0 && (
              <button className="btn-ghost" onClick={() => exportMarkdown(current.title, current.messages)}>
                <Download size={16} /> Exportar
              </button>
            )}
          </>
        }
      />
      <ErrorBanner error={error} />

      {blocked && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-ctl border border-wtx-warn/40 bg-wtx-warn/10 px-4 py-3 text-sm text-amber-100" role="status">
          <KeyRound size={18} className="shrink-0 text-wtx-warn" aria-hidden />
          <p className="min-w-0 flex-1">
            Nenhum provedor de IA está ativo. {canConfigure ? "Cadastre uma chave de API para começar a conversar." : "Peça ao administrador da empresa para cadastrar uma chave de API."}
          </p>
          {canConfigure && (
            <Link to="/ai-control" className="btn-secondary !py-1.5">
              Configurar provedores
            </Link>
          )}
        </div>
      )}

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[250px_1fr]">
        <aside className="card hidden min-h-0 overflow-y-auto p-2 lg:block" aria-label="Conversas">
          {conversations.length === 0 && <p className="p-3 text-xs leading-relaxed text-wtx-muted">Suas conversas aparecem aqui. Elas são privadas: nem o administrador as vê.</p>}
          {conversations.map((c) => (
            <div key={c.id} className={`group flex items-center gap-1 rounded-ctl px-2 py-2 text-sm ${current?.id === c.id ? "bg-wtx-raised text-white" : "text-wtx-muted hover:bg-wtx-raised/60"}`}>
              <button className="min-w-0 flex-1 truncate text-left" onClick={() => void open(c.id)} title={c.title}>
                {c.title}
              </button>
              <button className="opacity-0 transition-opacity hover:text-red-300 focus:opacity-100 group-hover:opacity-100" onClick={() => void remove(c)} aria-label={`Excluir ${c.title}`}>
                <Trash2 size={14} />
              </button>
            </div>
          ))}
        </aside>

        <section className="card flex min-h-0 min-w-0 flex-col">
          {conversations.length > 0 && (
            <div className="border-b border-wtx-border/70 p-2 lg:hidden">
              <select
                className="input !py-1.5 text-sm"
                aria-label="Conversas anteriores"
                value={current?.id ?? ""}
                onChange={(e) => (e.target.value ? void open(Number(e.target.value)) : (setCurrent(null), setExecution(null)))}
              >
                <option value="">Nova conversa</option>
                {conversations.map((c) => (
                  <option key={c.id} value={c.id}>{c.title}</option>
                ))}
              </select>
            </div>
          )}
          <div className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-5">
            {!current && !running && (
              <div className="mx-auto my-auto w-full max-w-xl">
                <div className="mb-2 flex items-center gap-2.5">
                  <Bot size={22} className="text-wtx-blue-text" aria-hidden />
                  <h2 className="text-xl font-semibold">Sobre o que vamos falar?</h2>
                </div>
                <p className="text-sm text-wtx-muted">
                  Em <b className="font-medium text-wtx-text">Resposta rápida</b> o WTX Master responde sozinho. Em <b className="font-medium text-wtx-text">Especialista</b> você escolhe o agente. Os modos colaborativos juntam vários agentes e uma revisão (plano Enterprise).
                </p>
                <div className="mt-5 grid gap-2 sm:grid-cols-2">
                  {STARTERS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      disabled={blocked}
                      onClick={() => setText(q)}
                      className="rounded-ctl border border-wtx-border bg-wtx-bg/40 px-3.5 py-3 text-left text-sm leading-snug text-wtx-text transition-colors hover:border-wtx-blue/60 hover:bg-wtx-raised disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {current?.messages.map((m) => (
              <div key={m.id} className={m.role === "user" ? "flex justify-end" : "min-w-0"}>
                <div className={m.role === "user" ? "max-w-[85%] rounded-panel rounded-br-md bg-wtx-blue/20 px-4 py-2.5 text-sm" : "max-w-3xl"}>
                  {m.role === "user" ? (
                    <>
                      <p className="whitespace-pre-wrap">{m.content}</p>
                      {m.attachments.map((a) => (
                        <span key={a.name} className="mr-1 mt-1 inline-flex items-center gap-1 text-xs text-wtx-muted"><FileText size={12} />{a.name}</span>
                      ))}
                    </>
                  ) : (
                    <>
                      <Markdown>{m.content}</Markdown>
                      {looksLikeSite(m.content) && (
                        <button className="btn-primary mt-3 !py-1.5 text-xs" onClick={() => void saveToSite(m.id, m.content)} disabled={savingSite === m.id}>
                          {savingSite === m.id ? <Loader2 size={13} className="animate-spin" /> : <Globe size={13} />} Salvar em Meu site
                        </button>
                      )}
                      {m.execution && (
                        <button className="mt-2 text-xs text-wtx-muted underline-offset-2 hover:text-wtx-text hover:underline" onClick={() => void toggleFlow(m.execution)} aria-expanded={showFlow === m.execution}>
                          {showFlow === m.execution ? "Ocultar agentes" : "Ver agentes que participaram"}
                        </button>
                      )}
                      {m.execution && showFlow === m.execution && (
                        <div className="mt-2 rounded-ctl border border-wtx-border/70 bg-wtx-bg/40 p-3">
                          {flows[m.execution] ? <ExecutionFlow runs={flows[m.execution].runs} /> : <Spinner />}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            ))}

            {execution && execution.status !== "completed" && (
              <div className="rounded-ctl border border-wtx-border/70 bg-wtx-bg/40 p-3.5" aria-live="polite">
                <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-wtx-muted">
                  {running && <Loader2 size={14} className="animate-spin text-wtx-blue-text" />}
                  <Badge tone={execution.status === "failed" ? "red" : "blue"}>{STATUS_LABEL[execution.status]}</Badge>
                  <span>{MODE_LABEL[execution.mode]}</span>
                  {running && (
                    <button className="btn-ghost ml-auto !px-2 !py-1 text-xs" onClick={() => void stop()} disabled={execution.cancel_requested}>
                      <Square size={12} /> {execution.cancel_requested ? "Interrompendo…" : "Interromper"}
                    </button>
                  )}
                </div>
                {execution.runs.length > 0 ? <ExecutionFlow runs={execution.runs} showDetails={false} /> : running && <p className="text-xs text-wtx-muted">Os agentes estão se preparando…</p>}
                {execution.error && (
                  <div className="mt-2 text-sm">
                    <p className="text-red-300">{execution.error}</p>
                    {execution.status === "failed" && (
                      <p className="mt-1 text-xs text-wtx-muted">
                        {canConfigure ? <>Confira a chave e o saldo do provedor em <Link to="/ai-control" className="text-wtx-blue-text underline underline-offset-2">Controle da IA</Link>. Se houver outro provedor ativo, ele assume sozinho.</> : "Avise o administrador da empresa para conferir a chave do provedor."}
                      </p>
                    )}
                  </div>
                )}
              </div>
            )}
            <div ref={bottom} />
          </div>

          <form onSubmit={send} className="border-t border-wtx-border/70 p-3">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <select className="input !w-auto !py-1.5 text-[13px]" value={mode} onChange={(e) => setMode(e.target.value as Mode)} aria-label="Modo de resposta">
                <option value="quick">{MODE_LABEL.quick}</option>
                <option value="specialist">{MODE_LABEL.specialist}</option>
                <option value="collaborative" disabled={!multi}>{MODE_LABEL.collaborative}{multi ? "" : " (Enterprise)"}</option>
                <option value="deep" disabled={!multi}>{MODE_LABEL.deep}{multi ? "" : " (Enterprise)"}</option>
              </select>
              {mode === "specialist" && (
                <select className="input !w-auto !py-1.5 text-[13px]" value={agent} onChange={(e) => setAgent(e.target.value)} aria-label="Agente especialista">
                  {specialists.map((a) => <option key={a.code} value={a.code}>{agentLabel(a.name)}</option>)}
                </select>
              )}
              <button type="button" className="btn-ghost !py-1.5 text-[13px]" onClick={() => fileInput.current?.click()}>
                <Paperclip size={14} /> Anexar texto
              </button>
              <input ref={fileInput} type="file" accept=".txt,.md,.csv,.json,.log" multiple hidden onChange={(e) => void onFiles(e.target.files)} />
              {files.map((f) => (
                <span key={f.name} className="inline-flex items-center gap-1.5 rounded-md bg-wtx-raised px-2 py-1 text-xs">
                  {f.name}
                  <button type="button" onClick={() => setFiles((cur) => cur.filter((x) => x !== f))} aria-label={`Remover ${f.name}`}><X size={12} /></button>
                </span>
              ))}
              {aiStatus?.simulated && <Badge tone="amber">Modo de teste: respostas simuladas</Badge>}
            </div>
            <div className="flex items-end gap-2">
              <textarea
                className="input min-h-[46px] resize-y"
                rows={2}
                maxLength={8000}
                placeholder={blocked ? "Cadastre um provedor de IA para conversar." : "Escreva sua pergunta. Enter envia, Shift+Enter quebra a linha."}
                value={text}
                disabled={blocked}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); }
                }}
                aria-label="Mensagem"
              />
              <button className="btn-primary !px-3.5 !py-3" disabled={!text.trim() || sending || running || blocked} aria-label="Enviar">
                {sending ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
