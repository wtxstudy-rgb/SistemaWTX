import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { useLocation } from "react-router-dom";
import { api, ApiError } from "../api";
import WtxHelp from "../components/WtxHelp";

const base = "/phase4";
type Row = Record<string, unknown>;
type MetricData = { conversations?: { total: number; by_status: { status: string; count: number }[] }; messages?: { total: number; inbound: number; outbound: number }; knowledge_documents?: { total: number; by_status: { status: string; count: number }[] }; as_of?: string };

function asRows(data: unknown): Row[] {
  if (Array.isArray(data)) return data as Row[];
  if (data && typeof data === "object" && Array.isArray((data as { results?: unknown[] }).results)) return (data as { results: Row[] }).results;
  return [];
}
function errorText(e: unknown) { return e instanceof ApiError ? e.message : "Não foi possível carregar os dados."; }

export default function Phase4() {
  const { pathname } = useLocation();
  const section = useMemo(() => pathname.replace(/^\//, ""), [pathname]);
  const [rows, setRows] = useState<Row[]>([]);
  const [metric, setMetric] = useState<MetricData | null>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Row[]>([]);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [selected, setSelected] = useState<Row | null>(null);
  const [thread, setThread] = useState<Row[]>([]);
  const [reply, setReply] = useState("");
  const [sendEnabled, setSendEnabled] = useState<boolean | null>(null);
  const [trigger, setTrigger] = useState("manual");
  const [action, setAction] = useState("tag_conversation");
  const [param, setParam] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      if (section === "bi") {
        setMetric(await api<MetricData>(`${base}/bi/metrics/`));
      } else {
        const url = section === "conhecimento" ? "knowledge/documents/" : section === "automacoes" ? "automation/rules/" : "conversations/";
        setRows(asRows(await api(`${base}/${url}`)));
      }
    } catch (e) { setError(errorText(e)); }
  }, [section]);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (section !== "atendimento") return;
    api<{ whatsapp_send_enabled: boolean }>(`${base}/conversations/channel/`).then(d => setSendEnabled(d.whatsapp_send_enabled)).catch(() => setSendEnabled(false));
  }, [section]);
  const loadThread = useCallback(async (id: unknown) => {
    try { setThread(asRows(await api(`${base}/messages/?conversation=${id}`))); } catch (e) { setError(errorText(e)); }
  }, []);
  useEffect(() => { if (selected) void loadThread(selected.id); else setThread([]); }, [selected, loadThread]);
  async function sendReply(e: FormEvent) {
    e.preventDefault(); if (!selected || !reply.trim()) return;
    setBusy(true); setError("");
    try { await api(`${base}/conversations/${selected.id}/send/`, { method: "POST", body: JSON.stringify({ body: reply }) }); setReply(""); await loadThread(selected.id); }
    catch (err) { setError(errorText(err)); await loadThread(selected.id); }
    finally { setBusy(false); }
  }

  async function createDocument(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError("");
    try {
      const doc = await api<Row>(`${base}/knowledge/documents/`, { method: "POST", body: JSON.stringify({ title, content, source: "Entrada manual" }) });
      await api(`${base}/knowledge/documents/${doc.id}/index/`, { method: "POST" });
      setTitle(""); setContent(""); setNotice("Documento indexado e pronto para busca."); await load();
    } catch (err) { setError(errorText(err)); }
    finally { setBusy(false); }
  }
  async function reindexAll() {
    setBusy(true); setError("");
    try { const r = await api<{ chunks: number; semantic: boolean }>(`${base}/knowledge/documents/reindex/`, { method: "POST" }); setNotice(`${r.chunks} trechos reindexados${r.semantic ? " com busca semântica." : " (busca semântica não está ativada no servidor; usando busca textual)."}`); await load(); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  async function searchKnowledge(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError("");
    try { const data = await api<{ results: Row[] }>(`${base}/knowledge/search/?q=${encodeURIComponent(query)}`); setResults(data.results || []); }
    catch (err) { setError(errorText(err)); }
    finally { setBusy(false); }
  }
  async function createRule(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError("");
    const parameters = action === "tag_conversation" ? { tag: param || "acompanhamento" } : action === "assign_conversation" ? { user_id: Number(param) } : { template: param, language: "pt_BR" };
    try {
      await api(`${base}/automation/rules/`, { method: "POST", body: JSON.stringify({ name: title, trigger, action, parameters, enabled: true }) });
      setTitle(""); setParam(""); setNotice(trigger === "manual" ? "Regra criada. Execute-a manualmente quando quiser." : "Regra criada. Ela roda sozinha a cada novo evento do gatilho escolhido."); await load();
    } catch (err) { setError(errorText(err)); }
    finally { setBusy(false); }
  }
  async function toggleRule(rule: Row) {
    setBusy(true); setError("");
    try { await api(`${base}/automation/rules/${rule.id}/`, { method: "PATCH", body: JSON.stringify({ enabled: !rule.enabled }) }); await load(); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  async function runRule(rule: Row) {
    const key = globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
    const conversationId = window.prompt("ID da conversa para etiquetar:");
    if (!conversationId) return;
    setBusy(true); setError("");
    try {
      await api(`${base}/automation/runs/`, { method: "POST", body: JSON.stringify({ rule: rule.id, idempotency_key: key, input: { conversation_id: Number(conversationId) } }) });
      setNotice("Execução registrada.");
    } catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  async function setConversationStatus(row: Row, status: string) {
    setBusy(true); setError("");
    try { await api(`${base}/conversations/${row.id}/`, { method: "PATCH", body: JSON.stringify({ status }) }); await load(); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }

  const titleMap: Record<string, string> = { conhecimento: "Base de conhecimento", automacoes: "Automações", atendimento: "Atendimento WhatsApp", bi: "Business Intelligence" };
  const titleText = titleMap[section] ?? "Módulos avançados";
  const card = "rounded-xl border border-wtx-border bg-wtx-surface p-5";
  const textField = "input";
  return <div className="space-y-6">
    <div><h1 className="text-[22px] font-semibold leading-tight sm:text-[28px]">{titleText}</h1><p className="mt-1.5 text-sm text-wtx-muted">Dados isolados por empresa. Recursos disponíveis dependem do plano e das integrações configuradas.</p></div>
    {error && <div role="alert" className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">{error}</div>}
    {notice && <div role="status" className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-300">{notice}<button className="ml-3 underline" onClick={() => setNotice("")}>Fechar</button></div>}

    {section === "conhecimento" && <div className="grid gap-5 lg:grid-cols-2">
      <section className={`${card} space-y-4`}><h2 className="font-semibold">Adicionar conteúdo</h2><form onSubmit={createDocument} className="space-y-3"><input className={textField} value={title} onChange={e => setTitle(e.target.value)} placeholder="Título do documento" required maxLength={240}/><textarea className={`${textField} min-h-40`} value={content} onChange={e => setContent(e.target.value)} placeholder="Cole texto para indexar" required/><button className="btn-primary" disabled={busy}>Salvar e indexar</button></form><p className="text-xs text-wtx-muted">Busca por significado (embeddings do Gemini) quando ativada no servidor; caso contrário, busca textual. Sempre com citações.</p><h3 className="pt-3 font-medium">Documentos ({rows.length})</h3><ul className="space-y-2">{rows.map(r => <li key={String(r.id)} className="flex justify-between rounded-lg bg-wtx-raised p-3 text-sm"><span>{String(r.title)}</span><span className="text-wtx-muted">{String(r.status)}{(r.metadata as Row | undefined)?.embedding_model ? " · semântico" : ""}{(r.metadata as Row | undefined)?.embedding_error ? " · sem vetores" : ""}</span></li>)}</ul><button className="btn-ghost" disabled={busy} onClick={() => void reindexAll()}>Reindexar todos</button></section>
      <section className={`${card} space-y-4`}><h2 className="font-semibold">Consultar conhecimento</h2><form onSubmit={searchKnowledge} className="flex gap-2"><input className={textField} value={query} onChange={e => setQuery(e.target.value)} placeholder="Pergunte sobre os documentos" required/><button className="btn-primary" disabled={busy}>Buscar</button></form><div className="space-y-3">{results.map(r => <article key={String(r.chunk_id)} className="rounded-lg bg-wtx-raised p-3"><p className="text-xs text-wtx-blue">{String(r.citation)} · {r.match === "semantic" ? "busca semântica" : "busca textual"} · relevância {String(r.score)}</p><p className="mt-2 whitespace-pre-wrap text-sm">{String(r.text)}</p></article>)}</div></section>
    </div>}

    {section === "automacoes" && <div className="grid gap-5 lg:grid-cols-[1fr_1.4fr]"><section className={`${card} space-y-4`}><h2 className="font-semibold">Criar regra</h2><form onSubmit={createRule} className="space-y-3">
      <input className={textField} value={title} onChange={e => setTitle(e.target.value)} placeholder="Nome da automação" required maxLength={160}/>
      <label className="block text-sm text-wtx-muted">Quando<select className={textField} value={trigger} onChange={e => setTrigger(e.target.value)}><option value="manual">Manualmente</option><option value="message_received">Chega uma mensagem</option><option value="conversation_opened">Uma conversa é aberta</option></select></label>
      <label className="block text-sm text-wtx-muted">Fazer<select className={textField} value={action} onChange={e => { setAction(e.target.value); setParam(""); }}><option value="tag_conversation">Adicionar etiqueta</option><option value="assign_conversation">Atribuir a um usuário</option><option value="send_template">Enviar template aprovado (WhatsApp)</option></select></label>
      <input className={textField} value={param} onChange={e => setParam(e.target.value)} required={action !== "tag_conversation"} inputMode={action === "assign_conversation" ? "numeric" : "text"} placeholder={action === "tag_conversation" ? "Etiqueta (padrão: acompanhamento)" : action === "assign_conversation" ? "ID do usuário responsável" : "Nome do template aprovado na Meta"}/>
      <p className="text-xs text-wtx-muted">Só ações pré-definidas, sem código arbitrário. Enviar template exige o WhatsApp configurado; se falhar, a execução fica registrada como “falhou”.</p>
      <button className="btn-primary" disabled={busy}>Criar regra</button></form></section>
      <section className={`${card} space-y-4`}><h2 className="font-semibold">Regras configuradas</h2>{rows.length ? rows.map(r => <article key={String(r.id)} className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-wtx-raised p-3"><div><p className="font-medium">{String(r.name)}</p><p className="text-xs text-wtx-muted">{String(r.trigger)} · {String(r.action)} · {r.enabled ? "ativa" : "pausada"}</p></div><div className="flex gap-2"><button className="btn-ghost" disabled={busy} onClick={() => void toggleRule(r)}>{r.enabled ? "Pausar" : "Ativar"}</button>{r.trigger === "manual" && <button className="btn-ghost" disabled={busy || !r.enabled} onClick={() => void runRule(r)}>Executar</button>}</div></article>) : <p className="text-sm text-wtx-muted">Nenhuma regra cadastrada.</p>}</section></div>}

    {section === "atendimento" && <div className="space-y-5"><WtxHelp /><div className="grid gap-5 lg:grid-cols-2"><section className={`${card} space-y-3`}><h2 className="font-semibold">Caixa de entrada</h2><p className="text-sm text-wtx-muted">Conversas recebidas via webhook Meta, quando configurado (veja Integrações).</p>{rows.length ? rows.map(r => <button key={String(r.id)} onClick={() => setSelected(r)} className={`block w-full rounded-lg p-3 text-left ${selected?.id === r.id ? "bg-wtx-blue/20" : "bg-wtx-raised"}`}><span className="font-medium">{String(r.wa_id || `Conversa ${r.id}`)}</span><span className="float-right text-xs text-wtx-muted">{String(r.status)}</span></button>) : <p className="text-sm text-wtx-muted">Nenhuma conversa chegou ainda.</p>}</section><section className={`${card} space-y-4`}><h2 className="font-semibold">Conversa</h2>{selected ? <><p className="text-sm">#{String(selected.id)} · {String(selected.wa_id)}</p>
      <div className="flex flex-wrap gap-2"><button className="btn-ghost" disabled={busy} onClick={() => void setConversationStatus(selected, "pending")}>Pendente</button><button className="btn-ghost" disabled={busy} onClick={() => void setConversationStatus(selected, "closed")}>Encerrar</button><button className="btn-ghost" disabled={busy} onClick={() => void setConversationStatus(selected, "open")}>Reabrir</button></div>
      <div className="max-h-80 space-y-2 overflow-y-auto rounded-lg bg-wtx-raised p-3" aria-live="polite">{thread.length ? thread.map(m => <div key={String(m.id)} className={`max-w-[85%] rounded-lg px-3 py-2 text-sm ${m.direction === "outbound" ? "ml-auto bg-wtx-blue/30" : "bg-wtx-surface"}`}><p className="whitespace-pre-wrap">{String(m.body || "(sem texto)")}</p><p className="mt-1 text-[11px] text-wtx-muted">{m.direction === "outbound" ? String(m.status) : "recebida"}</p></div>) : <p className="text-sm text-wtx-muted">Sem mensagens.</p>}</div>
      {sendEnabled ? <form onSubmit={sendReply} className="flex gap-2"><input className={textField} value={reply} onChange={e => setReply(e.target.value)} placeholder="Responder pelo WhatsApp" maxLength={4000} required/><button className="btn-primary" disabled={busy}>Enviar</button></form> : <p className="rounded-lg bg-amber-500/10 p-3 text-sm text-amber-200">Envio desabilitado: configure WHATSAPP_ACCESS_TOKEN e o número da empresa (WHATSAPP_TENANT_PHONE_IDS) no servidor. Veja Integrações.</p>}
      {sendEnabled && <p className="text-xs text-wtx-muted">Texto livre só é aceito pela Meta até 24 h após a última mensagem do cliente; depois disso, use uma automação com template aprovado.</p>}</> : <p className="text-sm text-wtx-muted">Selecione uma conversa.</p>}</section></div></div>}

    {section === "bi" && <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">{[
      ["Conversas", metric?.conversations?.total ?? "—"], ["Mensagens", metric?.messages?.total ?? "—"], ["Recebidas", metric?.messages?.inbound ?? "—"], ["Documentos", metric?.knowledge_documents?.total ?? "—"]
    ].map(([label, value]) => <div key={String(label)} className={card}><p className="text-sm text-wtx-muted">{String(label)}</p><p className="mt-2 break-words text-2xl font-semibold sm:text-3xl">{String(value)}</p></div>)}<div className={`${card} col-span-2 lg:col-span-4`}><h2 className="font-semibold">Status das conversas</h2><div className="mt-3 flex flex-wrap gap-2">{(metric?.conversations?.by_status ?? []).map(x => <span key={x.status} className="rounded-full bg-wtx-raised px-3 py-1 text-sm">{x.status}: {x.count}</span>)}</div><p className="mt-3 text-xs text-wtx-muted">Atualizado em {metric?.as_of ? new Date(metric.as_of).toLocaleString("pt-BR") : "—"}. Métricas agregadas; nenhum dado pessoal é enviado a provedores.</p></div></div>}
  </div>;
}
