import { Bot, Download, FileText, Loader2, Paperclip, Plus, Send, Square, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import {
  MODE_LABEL, STATUS_LABEL, type Agent, type Conversation, type ConversationDetail, type Execution, type Message, type Mode,
} from "../aiTypes";
import ExecutionFlow from "../components/ExecutionFlow";
import Markdown from "../components/Markdown";
import { Badge, ErrorBanner, PageHeader, Spinner } from "../components/ui";

type Page<T> = { results: T[] };
type Attachment = { name: string; text: string };

const MAX_FILE_CHARS = 30_000;
const ACTIVE = ["queued", "running"];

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
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [current, setCurrent] = useState<ConversationDetail | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [plan, setPlan] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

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
        const [, ag, ctx] = await Promise.all([loadList(), api<Agent[]>("/ai/agents/"), api<{ plan: string | null }>("/core/context/")]);
        setAgents(ag);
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

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!text.trim() || sending || running) return;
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

  return (
    <div className="flex h-[calc(100vh-7rem)] min-h-[480px] flex-col">
      <PageHeader
        title="WTX AI Chat"
        subtitle="Converse com o orquestrador. Os agentes sugerem e analisam; nenhuma ação no seu negócio é executada sozinha."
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

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[250px_1fr]">
        <aside className="card hidden min-h-0 overflow-y-auto p-2 lg:block" aria-label="Conversas">
          {conversations.length === 0 && <p className="p-3 text-xs text-wtx-muted">Suas conversas aparecem aqui. Elas são privadas: nem o administrador as vê.</p>}
          {conversations.map((c) => (
            <div key={c.id} className={`group flex items-center gap-1 rounded-lg px-2 py-2 text-sm ${current?.id === c.id ? "bg-wtx-raised text-white" : "text-wtx-muted hover:bg-wtx-raised/60"}`}>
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
          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
            {!current && !running && (
              <div className="mx-auto flex h-full max-w-md flex-col items-center justify-center text-center text-wtx-muted">
                <Bot size={32} className="mb-3 text-wtx-blue" />
                <p className="text-sm text-wtx-text">Como posso ajudar sua empresa hoje?</p>
                <p className="mt-1 text-xs">
                  Use <b>Resposta rápida</b> para dúvidas simples, <b>Especialista</b> para falar com um agente, ou os modos
                  colaborativos (plano Enterprise) para análises que juntam vários agentes.
                </p>
              </div>
            )}
            {current?.messages.map((m) => (
              <div key={m.id} className={m.role === "user" ? "flex justify-end" : "min-w-0"}>
                <div className={m.role === "user" ? "max-w-[85%] rounded-xl bg-wtx-blue/20 px-3.5 py-2.5 text-sm" : "max-w-full"}>
                  {m.role === "user" ? (
                    <>
                      <p className="whitespace-pre-wrap">{m.content}</p>
                      {m.attachments.map((a) => (
                        <span key={a.name} className="mt-1 mr-1 inline-flex items-center gap-1 text-[11px] text-wtx-muted"><FileText size={11} />{a.name}</span>
                      ))}
                    </>
                  ) : (
                    <>
                      <Markdown>{m.content}</Markdown>
                      {m.execution && (
                        <button className="mt-2 text-[11px] text-wtx-muted underline-offset-2 hover:text-wtx-text hover:underline" onClick={() => void toggleFlow(m.execution)}>
                          {showFlow === m.execution ? "Ocultar agentes" : "Ver agentes que participaram"}
                        </button>
                      )}
                      {m.execution && showFlow === m.execution && (
                        <div className="mt-2 rounded-lg border border-wtx-border p-3">
                          {flows[m.execution] ? <ExecutionFlow runs={flows[m.execution].runs} /> : <Spinner />}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            ))}

            {execution && execution.status !== "completed" && (
              <div className="rounded-lg border border-wtx-border p-3" aria-live="polite">
                <div className="mb-2 flex flex-wrap items-center gap-2 text-xs text-wtx-muted">
                  {running && <Loader2 size={14} className="animate-spin text-wtx-blue" />}
                  <Badge tone={execution.status === "failed" ? "red" : "blue"}>{STATUS_LABEL[execution.status]}</Badge>
                  <span>{MODE_LABEL[execution.mode]}</span>
                  {running && (
                    <button className="btn-ghost ml-auto !px-2 !py-1 text-xs" onClick={() => void stop()} disabled={execution.cancel_requested}>
                      <Square size={12} /> {execution.cancel_requested ? "Interrompendo…" : "Interromper"}
                    </button>
                  )}
                </div>
                {execution.runs.length > 0 && <ExecutionFlow runs={execution.runs} showDetails={false} />}
                {execution.error && <p className="mt-2 text-xs text-red-300">{execution.error}</p>}
              </div>
            )}
            <div ref={bottom} />
          </div>

          <form onSubmit={send} className="border-t border-wtx-border p-3">
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <select className="input !w-auto !py-1.5 text-xs" value={mode} onChange={(e) => setMode(e.target.value as Mode)} aria-label="Modo de resposta">
                <option value="quick">{MODE_LABEL.quick}</option>
                <option value="specialist">{MODE_LABEL.specialist}</option>
                <option value="collaborative" disabled={!multi}>{MODE_LABEL.collaborative}{multi ? "" : " (Enterprise)"}</option>
                <option value="deep" disabled={!multi}>{MODE_LABEL.deep}{multi ? "" : " (Enterprise)"}</option>
              </select>
              {mode === "specialist" && (
                <select className="input !w-auto !py-1.5 text-xs" value={agent} onChange={(e) => setAgent(e.target.value)} aria-label="Agente especialista">
                  {specialists.map((a) => <option key={a.code} value={a.code}>{a.name}</option>)}
                </select>
              )}
              <button type="button" className="btn-ghost !py-1.5 text-xs" onClick={() => fileInput.current?.click()}>
                <Paperclip size={14} /> Anexar texto
              </button>
              <input ref={fileInput} type="file" accept=".txt,.md,.csv,.json,.log" multiple hidden onChange={(e) => void onFiles(e.target.files)} />
              {files.map((f) => (
                <span key={f.name} className="inline-flex items-center gap-1 rounded bg-wtx-raised px-2 py-1 text-[11px]">
                  {f.name}
                  <button type="button" onClick={() => setFiles((cur) => cur.filter((x) => x !== f))} aria-label={`Remover ${f.name}`}><X size={11} /></button>
                </span>
              ))}
            </div>
            <div className="flex items-end gap-2">
              <textarea
                className="input min-h-[44px] resize-y"
                rows={2}
                maxLength={8000}
                placeholder="Escreva sua pergunta…"
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); }
                }}
                aria-label="Mensagem"
              />
              <button className="btn-primary" disabled={!text.trim() || sending || running} aria-label="Enviar">
                {sending ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
