import { ArrowDown, ArrowUp, ExternalLink, Globe, Laptop, Plus, Smartphone, Sparkles, Trash2, Wand2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, api } from "../api";
import { Badge, Empty, ErrorBanner, Field, Modal, PageHeader, Spinner } from "../components/ui";

type Row = Record<string, string>;
type Section = { id: string; type: string; show_form?: boolean; cta_target?: string; [key: string]: unknown };
type Draft = { business: Record<string, string>; sections: Section[] };
type FieldSpec = { key: string; label: string; max: number; long: boolean };
type SectionSpec = { label: string; fields: FieldSpec[]; list?: { key: string; item_label: string; max: number; fields: FieldSpec[] } };
type SiteData = {
  subdomain: string;
  template: string;
  accent: string;
  draft: Draft;
  is_published: boolean;
  published_at: string | null;
  has_unpublished_changes: boolean;
  public_url: string;
  base_domain: string;
  can_publish: boolean;
  templates: { value: string; label: string }[];
  spec: Record<string, SectionSpec>;
  section_order: string[];
};

const BUSINESS_FIELDS: { key: string; label: string; hint?: string }[] = [
  { key: "name", label: "Nome da empresa" },
  { key: "tagline", label: "Frase de identificação", hint: "Aparece junto ao nome, no topo." },
  { key: "whatsapp", label: "WhatsApp", hint: "Com DDD. Cria o botão de conversa." },
  { key: "phone", label: "Telefone" },
  { key: "email", label: "E-mail" },
  { key: "address", label: "Endereço" },
  { key: "hours", label: "Horário de atendimento" },
];

const TEMPLATE_HINT: Record<string, string> = {
  clean: "Claro e arejado",
  noir: "Escuro e elegante",
  classic: "Sóbrio, com serifa",
  bold: "Vibrante, com faixa na cor da marca",
  atelier: "Ateliê: papel quente e traço fino",
};

const uid = () => Math.random().toString(36).slice(2, 8);

export default function SitePage() {
  const [site, setSite] = useState<SiteData | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [template, setTemplate] = useState("clean");
  const [accent, setAccent] = useState("#2456D6");
  const [subdomain, setSubdomain] = useState("");
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [genOpen, setGenOpen] = useState(false);
  const [tab, setTab] = useState<"conteudo" | "aparencia" | "endereco">("conteudo");
  const [device, setDevice] = useState<"desktop" | "mobile">("desktop");
  const [html, setHtml] = useState("");
  const [check, setCheck] = useState<{ available: boolean; message: string } | null>(null);

  const apply = useCallback((s: SiteData) => {
    setSite(s);
    setDraft(s.draft);
    setTemplate(s.template);
    setAccent(s.accent);
    setSubdomain(s.subdomain);
    setDirty(false);
  }, []);

  useEffect(() => {
    api<SiteData>("/sites/site/").then(apply).catch(setError);
  }, [apply]);

  // Prévia: HTML gerado pelo servidor a partir do rascunho (mesmo com alterações ainda não salvas).
  const previewSeq = useRef(0);
  useEffect(() => {
    if (!draft) return;
    const seq = ++previewSeq.current;
    const t = setTimeout(() => {
      api<{ html: string }>("/sites/site/preview/", { method: "POST", body: JSON.stringify({ draft, template, accent }) })
        .then((r) => seq === previewSeq.current && setHtml(r.html))
        .catch(() => undefined);
    }, 500);
    return () => clearTimeout(t);
  }, [draft, template, accent]);

  // Verifica o endereço enquanto o usuário digita.
  useEffect(() => {
    const value = subdomain.trim();
    if (!site || !value || value === site.subdomain) {
      setCheck(null);
      return;
    }
    const t = setTimeout(() => {
      api<{ available: boolean; message: string }>(`/sites/site/subdomain/?value=${encodeURIComponent(value)}`).then(setCheck).catch(() => setCheck(null));
    }, 400);
    return () => clearTimeout(t);
  }, [subdomain, site]);

  const sections = useMemo(() => draft?.sections ?? [], [draft]);

  function edit(fn: (d: Draft) => Draft) {
    setDraft((d) => (d ? fn(d) : d));
    setDirty(true);
    setNotice("");
  }
  const setBusiness = (key: string, value: string) => edit((d) => ({ ...d, business: { ...d.business, [key]: value } }));
  const setSection = (index: number, patch: Partial<Section>) =>
    edit((d) => ({ ...d, sections: d.sections.map((s, i) => (i === index ? { ...s, ...patch } : s)) }));
  const moveSection = (index: number, dir: -1 | 1) =>
    edit((d) => {
      const next = [...d.sections];
      const to = index + dir;
      if (to < 0 || to >= next.length) return d;
      [next[index], next[to]] = [next[to], next[index]];
      return { ...d, sections: next };
    });
  const removeSection = (index: number) => edit((d) => ({ ...d, sections: d.sections.filter((_, i) => i !== index) }));
  const addSection = (type: string) => edit((d) => ({ ...d, sections: [...d.sections, { id: `${type}-${uid()}`, type, ...(type === "contact" ? { show_form: true } : {}) }] }));

  async function run<T>(label: string, fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(label);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e);
    } finally {
      setBusy("");
    }
  }

  const save = () =>
    run("save", async () => {
      const s = await api<SiteData>("/sites/site/", { method: "PUT", body: JSON.stringify({ draft, template, accent, subdomain }) });
      apply(s);
      setNotice("Rascunho salvo. O site no ar só muda quando você publicar.");
      return s;
    });

  const publish = () =>
    run("publish", async () => {
      await api("/sites/site/", { method: "PUT", body: JSON.stringify({ draft, template, accent, subdomain }) });
      const s = await api<SiteData>("/sites/site/publish/", { method: "POST" });
      apply(s);
      setNotice("Site publicado.");
    });

  const unpublish = () =>
    run("unpublish", async () => {
      if (!window.confirm("Tirar o site do ar? O endereço deixa de abrir até você publicar de novo.")) return;
      apply(await api<SiteData>("/sites/site/unpublish/", { method: "POST" }));
      setNotice("Site fora do ar. Seu rascunho continua salvo.");
    });

  if (error && !site) {
    const blocked = error instanceof ApiError && error.status === 403;
    return (
      <div>
        <PageHeader title="Meu site" subtitle="Crie e publique o site da sua empresa." />
        {blocked ? (
          <Empty icon={Globe}>O site da empresa está disponível nos planos Profissional e Enterprise, para perfis de gerente ou administrador. Veja seu plano em “Plano e limites”.</Empty>
        ) : (
          <ErrorBanner error={error} />
        )}
      </div>
    );
  }
  if (!site || !draft) return <Spinner />;

  const addable = site.section_order.filter((t) => t !== "hero" || !sections.some((s) => s.type === "hero"));
  const live = site.is_published;

  return (
    <div>
      <PageHeader
        title="Meu site"
        subtitle="Monte o site da sua empresa, confira a prévia e publique. Os pedidos de contato chegam direto no seu CRM."
        actions={
          <>
            {live ? <Badge tone="green">No ar</Badge> : <Badge>Não publicado</Badge>}
            {live && site.has_unpublished_changes && !dirty && <Badge tone="amber">Alterações não publicadas</Badge>}
            {dirty && <Badge tone="amber">Alterações não salvas</Badge>}
            <button className="btn-secondary" onClick={() => setGenOpen(true)} disabled={!!busy}>
              <Sparkles size={16} /> Gerar com IA ou modelo
            </button>
            <button className="btn-secondary" onClick={save} disabled={!!busy || !dirty}>
              {busy === "save" ? "Salvando…" : "Salvar rascunho"}
            </button>
            <button className="btn-primary" onClick={publish} disabled={!!busy || !site.can_publish || (live && !dirty && !site.has_unpublished_changes)}>
              {busy === "publish" ? "Publicando…" : live ? "Publicar alterações" : "Publicar"}
            </button>
          </>
        }
      />

      <ErrorBanner error={error} />
      {notice && (
        <div role="status" className="mb-4 rounded-ctl border border-wtx-border bg-wtx-raised px-3.5 py-2.5 text-sm">
          {notice}
        </div>
      )}
      {!site.can_publish && (
        <div className="mb-4 rounded-ctl border border-wtx-warn/40 bg-wtx-warn/10 px-3.5 py-2.5 text-sm text-amber-200">
          A publicação ainda não está configurada neste servidor (falta definir o domínio dos sites). Você já pode montar o rascunho.
        </div>
      )}
      {live && site.public_url && (
        <p className="mb-4 text-sm">
          Seu site está em{" "}
          <a className="inline-flex items-center gap-1 text-wtx-blue-text underline" href={site.public_url} target="_blank" rel="noopener noreferrer">
            {site.public_url} <ExternalLink size={13} aria-hidden />
          </a>
        </p>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <div className="min-w-0 space-y-4">
          <div className="flex gap-1 rounded-ctl border border-wtx-border bg-wtx-surface p-1" role="tablist">
            {(
              [
                ["conteudo", "Conteúdo"],
                ["aparencia", "Aparência"],
                ["endereco", "Endereço"],
              ] as const
            ).map(([key, label]) => (
              <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)} className={`flex-1 rounded-md px-3 py-1.5 text-sm ${tab === key ? "bg-wtx-raised font-medium" : "text-wtx-muted hover:text-wtx-text"}`}>
                {label}
              </button>
            ))}
          </div>

          {tab === "conteudo" && (
            <>
              <section className="card space-y-3 p-4">
                <h2 className="text-sm font-semibold">Dados da empresa</h2>
                <div className="grid gap-3 sm:grid-cols-2">
                  {BUSINESS_FIELDS.map((f) => (
                    <Field key={f.key} label={f.label} hint={f.hint}>
                      <input className="input" value={draft.business[f.key] ?? ""} onChange={(e) => setBusiness(f.key, e.target.value)} />
                    </Field>
                  ))}
                </div>
              </section>

              {sections.map((s, i) => {
                const spec = site.spec[s.type];
                if (!spec) return null;
                const items = (spec.list ? (s[spec.list.key] as Row[] | undefined) : undefined) ?? [];
                return (
                  <section key={s.id} className="card space-y-3 p-4">
                    <div className="flex items-center justify-between gap-2">
                      <h2 className="text-sm font-semibold">{spec.label}</h2>
                      <div className="flex items-center gap-1">
                        <button className="btn-ghost !p-1.5" onClick={() => moveSection(i, -1)} disabled={i === 0} aria-label={`Subir ${spec.label}`}>
                          <ArrowUp size={16} />
                        </button>
                        <button className="btn-ghost !p-1.5" onClick={() => moveSection(i, 1)} disabled={i === sections.length - 1} aria-label={`Descer ${spec.label}`}>
                          <ArrowDown size={16} />
                        </button>
                        <button className="btn-ghost !p-1.5" onClick={() => removeSection(i)} aria-label={`Remover ${spec.label}`}>
                          <Trash2 size={16} />
                        </button>
                      </div>
                    </div>
                    {spec.fields.map((f) => (
                      <Field key={f.key} label={f.label}>
                        {f.long ? (
                          <textarea className="input min-h-[84px]" maxLength={f.max} value={(s[f.key] as string) ?? ""} onChange={(e) => setSection(i, { [f.key]: e.target.value })} />
                        ) : (
                          <input className="input" maxLength={f.max} value={(s[f.key] as string) ?? ""} onChange={(e) => setSection(i, { [f.key]: e.target.value })} />
                        )}
                      </Field>
                    ))}
                    {s.type === "hero" && (
                      <Field label="O botão leva para">
                        <select className="input" value={s.cta_target ?? "contact"} onChange={(e) => setSection(i, { cta_target: e.target.value })}>
                          <option value="contact">Formulário de contato</option>
                          <option value="whatsapp">WhatsApp</option>
                          <option value="phone">Telefone</option>
                        </select>
                      </Field>
                    )}
                    {s.type === "contact" && (
                      <label className="flex items-center gap-2 text-sm">
                        <input type="checkbox" checked={s.show_form !== false} onChange={(e) => setSection(i, { show_form: e.target.checked })} />
                        Mostrar formulário (os envios viram contatos no CRM)
                      </label>
                    )}
                    {spec.list && (
                      <div className="space-y-3">
                        {items.map((item, n) => (
                          <div key={n} className="rounded-ctl border border-wtx-border p-3">
                            <div className="mb-2 flex items-center justify-between">
                              <span className="text-xs text-wtx-muted">
                                {spec.list!.item_label} {n + 1}
                              </span>
                              <button className="btn-ghost !p-1" onClick={() => setSection(i, { [spec.list!.key]: items.filter((_, k) => k !== n) })} aria-label={`Remover ${spec.list!.item_label} ${n + 1}`}>
                                <Trash2 size={14} />
                              </button>
                            </div>
                            <div className="space-y-2">
                              {spec.list!.fields.map((f) =>
                                f.long ? (
                                  <textarea key={f.key} className="input min-h-[64px]" placeholder={f.label} aria-label={f.label} maxLength={f.max} value={item[f.key] ?? ""} onChange={(e) => setSection(i, { [spec.list!.key]: items.map((r, k) => (k === n ? { ...r, [f.key]: e.target.value } : r)) })} />
                                ) : (
                                  <input key={f.key} className="input" placeholder={f.label} aria-label={f.label} maxLength={f.max} value={item[f.key] ?? ""} onChange={(e) => setSection(i, { [spec.list!.key]: items.map((r, k) => (k === n ? { ...r, [f.key]: e.target.value } : r)) })} />
                                ),
                              )}
                            </div>
                          </div>
                        ))}
                        {items.length < spec.list.max && (
                          <button className="btn-secondary" onClick={() => setSection(i, { [spec.list!.key]: [...items, Object.fromEntries(spec.list!.fields.map((f) => [f.key, ""]))] })}>
                            <Plus size={15} /> Adicionar {spec.list.item_label.toLowerCase()}
                          </button>
                        )}
                      </div>
                    )}
                  </section>
                );
              })}

              {addable.length > 0 && sections.length < 12 && (
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm text-wtx-muted">Adicionar seção:</span>
                  {addable.map((t) => (
                    <button key={t} className="btn-secondary" onClick={() => addSection(t)}>
                      <Plus size={14} /> {site.spec[t].label}
                    </button>
                  ))}
                </div>
              )}
              {sections.length === 0 && <Empty icon={Wand2}>Seu site ainda não tem seções. Use “Gerar com IA ou modelo” para começar com um rascunho.</Empty>}
            </>
          )}

          {tab === "aparencia" && (
            <section className="card space-y-4 p-4">
              <div>
                <h2 className="mb-2 text-sm font-semibold">Modelo visual</h2>
                <div className="grid gap-2 sm:grid-cols-3">
                  {site.templates.map((t) => (
                    <button
                      key={t.value}
                      onClick={() => {
                        setTemplate(t.value);
                        setDirty(true);
                      }}
                      aria-pressed={template === t.value}
                      className={`rounded-ctl border p-3 text-left text-sm ${template === t.value ? "border-wtx-blue bg-wtx-blue/10" : "border-wtx-border hover:bg-wtx-raised"}`}
                    >
                      <span className="block font-medium">{t.label}</span>
                      <span className="text-xs text-wtx-muted">{TEMPLATE_HINT[t.value] ?? ""}</span>
                    </button>
                  ))}
                </div>
              </div>
              <Field label="Cor de destaque" hint="Usada nos botões e links. O texto sobre ela ajusta o contraste sozinho.">
                <div className="flex items-center gap-3">
                  <input
                    type="color"
                    aria-label="Escolher cor"
                    value={/^#[0-9a-fA-F]{6}$/.test(accent) ? accent : "#2456D6"}
                    onChange={(e) => {
                      setAccent(e.target.value.toUpperCase());
                      setDirty(true);
                    }}
                    className="h-10 w-14 cursor-pointer rounded-md border border-wtx-border bg-transparent"
                  />
                  <input
                    className="input max-w-[9rem]"
                    value={accent}
                    onChange={(e) => {
                      setAccent(e.target.value);
                      setDirty(true);
                    }}
                    aria-label="Código da cor"
                  />
                </div>
              </Field>
            </section>
          )}

          {tab === "endereco" && (
            <section className="card space-y-3 p-4">
              <Field label="Endereço do site" hint={site.base_domain ? "Use letras minúsculas, números e hífen." : "O domínio dos sites ainda não foi configurado no servidor."}>
                <div className="flex items-center gap-2">
                  <input
                    className="input"
                    value={subdomain}
                    onChange={(e) => {
                      setSubdomain(e.target.value.toLowerCase());
                      setDirty(true);
                    }}
                    placeholder="minha-empresa"
                    autoComplete="off"
                    spellCheck={false}
                  />
                  {site.base_domain && <span className="whitespace-nowrap text-sm text-wtx-muted">.{site.base_domain}</span>}
                </div>
              </Field>
              {check && <p className={`text-sm ${check.available ? "text-green-300" : "text-red-300"}`}>{check.message}</p>}
              <p className="text-xs text-wtx-muted">Domínio próprio (como www.suaempresa.com.br) ainda não está disponível. Ele entra numa próxima etapa.</p>
              {live && (
                <button className="btn-secondary" onClick={unpublish} disabled={!!busy}>
                  Tirar do ar
                </button>
              )}
            </section>
          )}
        </div>

        <div className="min-w-0">
          <div className="sticky top-4 space-y-2">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Prévia</h2>
              <div className="flex gap-1">
                <button className={`btn-ghost !p-1.5 ${device === "desktop" ? "bg-wtx-raised" : ""}`} onClick={() => setDevice("desktop")} aria-label="Ver no computador" aria-pressed={device === "desktop"}>
                  <Laptop size={16} />
                </button>
                <button className={`btn-ghost !p-1.5 ${device === "mobile" ? "bg-wtx-raised" : ""}`} onClick={() => setDevice("mobile")} aria-label="Ver no celular" aria-pressed={device === "mobile"}>
                  <Smartphone size={16} />
                </button>
              </div>
            </div>
            <div className="overflow-hidden rounded-float border border-wtx-border bg-white">
              {/* sandbox sem permissões: a prévia não executa scripts nem envia formulários */}
              <iframe title="Prévia do site" sandbox="" srcDoc={html} className={`mx-auto block h-[70vh] bg-white ${device === "mobile" ? "w-[390px] max-w-full" : "w-full"}`} />
            </div>
            <p className="text-xs text-wtx-muted">Revise todos os textos antes de publicar, principalmente os gerados automaticamente: preços, endereços e depoimentos precisam ser reais.</p>
          </div>
        </div>
      </div>

      {genOpen && (
        <GenerateModal
          hasContent={sections.length > 1}
          onClose={() => setGenOpen(false)}
          onDone={(s, msg) => {
            apply(s);
            setDirty(false);
            setNotice(msg);
            setGenOpen(false);
          }}
        />
      )}
    </div>
  );
}

function GenerateModal({ hasContent, onClose, onDone }: { hasContent: boolean; onClose: () => void; onDone: (s: SiteData, msg: string) => void }) {
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState<"" | "ai" | "template">("");
  const [error, setError] = useState<unknown>(null);

  async function go(mode: "ai" | "template") {
    if (hasContent && !window.confirm("Isso substitui o texto do seu rascunho atual (o site publicado não muda). Continuar?")) return;
    setBusy(mode);
    setError(null);
    try {
      const r = await api<SiteData & { notice?: string; generated_with?: string }>("/sites/site/generate/", { method: "POST", body: JSON.stringify({ mode, description }) });
      const msg = r.generated_with === "ai" ? "Rascunho gerado com IA. Revise os textos antes de publicar." : `Rascunho criado a partir do modelo pronto. ${r.notice ?? ""}`.trim();
      onDone(r, msg);
    } catch (e) {
      setError(e);
      setBusy("");
    }
  }

  return (
    <Modal title="Gerar o rascunho do site" onClose={onClose}>
      <div className="space-y-4">
        <ErrorBanner error={error} />
        <Field label="Conte sobre a empresa" hint="O que vocês fazem, para quem e o que os clientes mais pedem. Quanto mais específico, melhor o texto.">
          <textarea className="input min-h-[120px]" maxLength={1500} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Ex.: Clínica de fisioterapia em Brasília, atendemos esportistas e idosos, com horário estendido." />
        </Field>
        <div className="grid gap-2 sm:grid-cols-2">
          <button className="btn-primary justify-center" onClick={() => go("ai")} disabled={!!busy}>
            <Sparkles size={16} /> {busy === "ai" ? "Gerando…" : "Gerar com IA"}
          </button>
          <button className="btn-secondary justify-center" onClick={() => go("template")} disabled={!!busy}>
            {busy === "template" ? "Criando…" : "Usar modelo pronto"}
          </button>
        </div>
        <p className="text-xs text-wtx-muted">A IA usa a franquia do seu plano. Se ela não estiver disponível, o modelo pronto é aplicado e você edita à mão. Nada vai ao ar sem você publicar.</p>
      </div>
    </Modal>
  );
}
