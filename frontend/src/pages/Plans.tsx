import { Check, Minus, Sparkles } from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { fmt, type Wallet } from "../components/TokenWidget";
import { ErrorBanner, PageHeader } from "../components/ui";

type Plan = {
  id: number; code: string; name: string; price_monthly: string; price_yearly: string; max_users: number; ai_monthly_token_limit: number;
  trial_tokens: number; max_agents: number; max_contacts: number; max_rag_mb: number; max_integrations: number; max_sites: number;
  max_model_weight: string; rate_limit_per_minute: number; features: Record<string, boolean>;
};
type Pack = { id: number; code: string; name: string; tokens: number; price: string; validity_days: number };
type Catalog = { packages: Pack[]; weights: { model: string; weight: string; custom: boolean }[] };
type Summary = { subscription: { status: string; billing_cycle?: string; plan: { code: string } } };

const brl = (v: number | string) => Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL", minimumFractionDigits: 0, maximumFractionDigits: 2 });
const mb = (n: number) => (n >= 1024 ? `${n / 1024} GB` : `${n} MB`);
const lim = (n: number) => (n === 0 ? "Ilimitadas" : fmt(n));

const FEATURES: [string, string][] = [
  ["support", "Atendimento"], ["scheduling", "Agendamentos"], ["automations", "Automações"], ["knowledge", "Base de conhecimento"],
  ["bi", "Business Intelligence"], ["sites", "Meu site"], ["multi_agent", "Multiagentes (colaborativo e análise profunda)"], ["custom_integrations", "Integrações customizadas"],
];

const FAQ: [string, string][] = [
  ["O que é um token?", "É a unidade que a IA usa para ler e escrever texto. Uma resposta curta gasta cerca de 1.500 tokens reais."],
  ["Por que existem pesos por modelo?", "Modelos mais avançados custam mais para a WTX. Por isso cada modelo tem um peso: um modelo de peso 2× gasta o dobro dos tokens da franquia. A tabela de pesos é pública abaixo."],
  ["Os tokens acumulam?", "Os tokens do plano valem até o fim do ciclo de 30 dias e não acumulam. Os pacotes extras valem 90 dias."],
  ["O que acontece quando os tokens acabam?", "A IA da WTX pausa. Nada é cobrado automaticamente. Você pode comprar um pacote ou fazer upgrade. Se tiver sua própria chave de IA cadastrada, ela continua funcionando."],
  ["Posso usar minha própria chave de IA?", "Sim. O uso com a sua chave é cobrado direto pelo seu provedor e não gasta os tokens da WTX."],
  ["Como é a ordem de uso?", "Primeiro os tokens do plano, depois os de pacotes e por último os bônus."],
];

export default function Plans() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [plans, setPlans] = useState<Plan[]>([]);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [current, setCurrent] = useState<Summary | null>(null);
  const [yearly, setYearly] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState("");
  const [coupon, setCoupon] = useState("");
  const [couponMsg, setCouponMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    api<Plan[]>("/billing/plans/").then((p) => setPlans([...p].sort((a, b) => Number(a.price_monthly) - Number(b.price_monthly)))).catch(setError);
    api<Catalog>("/billing/tokens/catalog/").then(setCatalog).catch(() => undefined);
    api<Wallet>("/billing/tokens/wallet/").then(setWallet).catch(() => undefined);
    api<Summary>("/billing/summary/").then(setCurrent).catch(() => undefined);
  }, []);

  const currentCode = current?.subscription.plan.code;
  const active = current?.subscription.status === "active";
  const featured = useMemo(() => (plans.find((p) => p.code === "professional") ?? plans[1])?.code, [plans]);

  async function go(path: string, body: object, key: string) {
    setBusy(key);
    setError(null);
    try {
      const r = await api<{ checkout_url: string }>(path, { method: "POST", body: JSON.stringify(body) });
      if (!/^https:\/\//.test(r.checkout_url)) throw new ApiError(502, "Endereço de pagamento inválido.", null);
      window.location.assign(r.checkout_url);
    } catch (e) {
      setError(e);
      setBusy("");
    }
  }

  async function redeem(e: FormEvent) {
    e.preventDefault();
    setCouponMsg(null);
    try {
      const r = await api<{ tokens: number } & Wallet>("/billing/coupons/redeem/", { method: "POST", body: JSON.stringify({ code: coupon }) });
      setWallet(r);
      setCoupon("");
      setCouponMsg({ ok: true, text: `Cupom aplicado: +${fmt(r.tokens)} tokens de bônus.` });
    } catch (err) {
      setCouponMsg({ ok: false, text: err instanceof ApiError ? err.message : "Não foi possível aplicar o cupom." });
    }
  }

  return (
    <div className="space-y-10">
      <PageHeader title="Planos" subtitle="Escolha o plano da sua empresa. Troque quando quiser." />
      <ErrorBanner error={error} />

      {wallet && (
        <section className="card flex flex-wrap items-center justify-between gap-4 p-5">
          <div>
            <p className="text-sm text-wtx-muted">Seu saldo de tokens de IA</p>
            <p className="mt-1 text-2xl font-semibold">{fmt(wallet.balance)}</p>
            <p className="mt-1 text-xs text-wtx-muted">
              ≈ {fmt(wallet.estimated_replies)} respostas · plano {fmt(wallet.plan_balance)} · pacotes {fmt(wallet.pack_balance)}
              {wallet.cycle_end ? ` · renova em ${new Date(wallet.cycle_end).toLocaleDateString("pt-BR")}` : ""}
            </p>
          </div>
          {wallet.level !== "ok" && <span className={`rounded-full px-3 py-1 text-sm ${wallet.level === "exhausted" ? "bg-wtx-danger/15 text-red-300" : "bg-wtx-warn/15 text-amber-300"}`}>{wallet.level === "exhausted" ? "Tokens esgotados" : "Mais de 80% usado"}</span>}
        </section>
      )}

      <div className="flex items-center justify-center gap-3" role="group" aria-label="Ciclo de cobrança">
        <button className={`rounded-full px-4 py-1.5 text-sm ${!yearly ? "bg-wtx-blue text-white" : "bg-wtx-raised text-wtx-muted"}`} aria-pressed={!yearly} onClick={() => setYearly(false)}>Mensal</button>
        <button className={`rounded-full px-4 py-1.5 text-sm ${yearly ? "bg-wtx-blue text-white" : "bg-wtx-raised text-wtx-muted"}`} aria-pressed={yearly} onClick={() => setYearly(true)}>Anual <span className="ml-1 text-xs opacity-90">−20%</span></button>
      </div>

      <section className="grid gap-5 lg:grid-cols-3" aria-label="Planos disponíveis">
        {plans.map((p) => {
          const isFeatured = p.code === featured;
          const priced = Number(p.price_monthly) > 0;
          const useYear = yearly && Number(p.price_yearly) > 0;
          const perMonth = useYear ? Number(p.price_yearly) / 12 : Number(p.price_monthly);
          const isCurrent = active && currentCode === p.code && (current?.subscription.billing_cycle ?? "monthly") === (useYear ? "yearly" : "monthly");
          return (
            <article key={p.id} className={`relative flex flex-col rounded-panel border p-6 ${isFeatured ? "border-wtx-blue bg-wtx-surface shadow-[0_0_32px_rgba(47,107,255,0.25)] lg:-mt-3 lg:pb-9" : "border-wtx-border bg-wtx-surface"}`}>
              {isFeatured && <span className="absolute -top-3 left-1/2 flex -translate-x-1/2 items-center gap-1 rounded-full bg-wtx-blue px-3 py-1 text-xs font-semibold text-white"><Sparkles size={12} aria-hidden />Mais popular</span>}
              <h2 className="text-lg font-semibold">{p.name.replace("WTX ", "")}</h2>
              <p className="mt-4 text-4xl font-semibold">{priced ? brl(perMonth) : "—"}<span className="text-sm font-normal text-wtx-muted">/mês</span></p>
              <p className="mt-1 h-4 text-xs text-wtx-muted">{priced && useYear ? `Cobrado ${brl(p.price_yearly)} por ano` : priced ? "Cobrado mensalmente" : "Preço a definir"}</p>
              <ul className="mt-6 flex-1 space-y-2.5 text-sm">
                {[
                  `${fmt(p.max_users)} usuários`,
                  `${fmt(p.ai_monthly_token_limit)} tokens de IA por mês`,
                  `${p.max_agents} agente${p.max_agents > 1 ? "s" : ""} de IA ativo${p.max_agents > 1 ? "s" : ""}`,
                  `${fmt(p.max_contacts)} contatos no CRM`,
                  `${mb(p.max_rag_mb)} de base de conhecimento`,
                  p.max_integrations === 0 ? "Integrações ilimitadas" : `${p.max_integrations} integraç${p.max_integrations === 1 ? "ão" : "ões"}`,
                ].map((t) => (
                  <li key={t} className="flex gap-2"><Check size={16} className="mt-0.5 shrink-0 text-wtx-blue-text" aria-hidden />{t}</li>
                ))}
              </ul>
              <button
                className={`${isFeatured ? "btn-primary" : "btn-ghost border border-wtx-border"} mt-6 w-full justify-center`}
                disabled={!isAdmin || !priced || isCurrent || busy === p.code}
                onClick={() => void go("/billing/checkout/", { plan_code: p.code, cycle: useYear ? "yearly" : "monthly" }, p.code)}
              >
                {isCurrent ? "Seu plano atual" : !priced ? "Em breve" : busy === p.code ? "Abrindo pagamento…" : `Assinar ${useYear ? "anual" : "mensal"}`}
              </button>
              {!isAdmin && <p className="mt-2 text-center text-xs text-wtx-muted">Somente o administrador da empresa pode contratar.</p>}
              <p className="mt-3 text-center text-xs text-wtx-muted">Teste grátis de 14 dias com {fmt(p.trial_tokens)} tokens</p>
            </article>
          );
        })}
      </section>

      {plans.length > 0 && (
        <section aria-label="Comparação de planos" className="overflow-x-auto">
          <h2 className="mb-3 text-lg font-semibold">Compare os planos</h2>
          <table className="w-full min-w-[640px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-wtx-border text-left text-wtx-muted">
                <th className="py-2 pr-4 font-medium">Recurso</th>
                {plans.map((p) => <th key={p.id} className="px-3 py-2 font-medium text-wtx-text">{p.name.replace("WTX ", "")}</th>)}
              </tr>
            </thead>
            <tbody>
              {([
                ["Usuários", (p: Plan) => fmt(p.max_users)],
                ["Tokens de IA por mês", (p: Plan) => fmt(p.ai_monthly_token_limit)],
                ["Agentes de IA ativos", (p: Plan) => String(p.max_agents)],
                ["Contatos no CRM", (p: Plan) => fmt(p.max_contacts)],
                ["Base de conhecimento", (p: Plan) => mb(p.max_rag_mb)],
                ["Integrações", (p: Plan) => lim(p.max_integrations)],
                ["Sites (Meu site)", (p: Plan) => (p.max_sites ? String(p.max_sites) : "—")],
                ["Peso máximo de modelo", (p: Plan) => (Number(p.max_model_weight) >= 999 ? "Todos" : `até ${Number(p.max_model_weight)}×`)],
                ["Chamadas de IA por minuto", (p: Plan) => String(p.rate_limit_per_minute)],
              ] as [string, (p: Plan) => string][]).map(([label, fn]) => (
                <tr key={label} className="border-b border-wtx-border/60"><td className="py-2.5 pr-4 text-wtx-muted">{label}</td>{plans.map((p) => <td key={p.id} className="px-3 py-2.5">{fn(p)}</td>)}</tr>
              ))}
              {FEATURES.map(([key, label]) => (
                <tr key={key} className="border-b border-wtx-border/60">
                  <td className="py-2.5 pr-4 text-wtx-muted">{label}</td>
                  {plans.map((p) => <td key={p.id} className="px-3 py-2.5">{p.features[key] ? <Check size={16} className="text-wtx-success" aria-label="Incluído" /> : <Minus size={16} className="text-wtx-muted" aria-label="Não incluído" />}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {catalog && catalog.packages.length > 0 && (
        <section aria-label="Pacotes de tokens">
          <h2 className="text-lg font-semibold">Precisa de mais tokens?</h2>
          <p className="mt-1 text-sm text-wtx-muted">Pacotes extras valem 90 dias e entram depois da franquia do plano. {wallet && !wallet.can_buy ? "Disponíveis para empresas com assinatura ativa." : ""}</p>
          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            {catalog.packages.map((k) => (
              <div key={k.id} className="card p-5">
                <h3 className="font-medium">{k.name}</h3>
                <p className="mt-2 text-2xl font-semibold">{brl(k.price)}</p>
                <p className="mt-1 text-sm text-wtx-muted">{fmt(k.tokens)} tokens · {brl((Number(k.price) / k.tokens) * 1_000_000)} por milhão</p>
                <button className="btn-ghost mt-4 w-full justify-center border border-wtx-border" disabled={!isAdmin || !wallet?.can_buy || busy === `p${k.id}`} onClick={() => void go("/billing/tokens/purchase/", { package_id: k.id }, `p${k.id}`)}>
                  {busy === `p${k.id}` ? "Abrindo pagamento…" : "Comprar"}
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {isAdmin && (
        <section aria-label="Cupom">
          <h2 className="text-lg font-semibold">Tem um cupom?</h2>
          <form onSubmit={redeem} className="mt-3 flex max-w-md gap-2">
            <input className="input flex-1 uppercase" placeholder="Código do cupom" aria-label="Código do cupom" value={coupon} onChange={(e) => setCoupon(e.target.value)} maxLength={40} required />
            <button className="btn-primary">Aplicar</button>
          </form>
          {couponMsg && <p role="status" className={`mt-2 text-sm ${couponMsg.ok ? "text-emerald-400" : "text-red-300"}`}>{couponMsg.text}</p>}
        </section>
      )}

      {catalog && (
        <section aria-label="Gasto por modelo">
          <h2 className="text-lg font-semibold">Quanto cada modelo gasta</h2>
          <p className="mt-1 text-sm text-wtx-muted">Cada chamada gasta (tokens de entrada + saída) × o peso do modelo. Peso 1× é o modelo de referência.</p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {catalog.weights.map((w) => (
              <div key={w.model} className="flex items-center justify-between rounded-ctl border border-wtx-border bg-wtx-surface px-3 py-2 text-sm">
                <span className="truncate text-wtx-muted">{w.model}</span><span className="ml-3 font-medium">{w.weight}×</span>
              </div>
            ))}
          </div>
        </section>
      )}

      <section aria-label="Perguntas frequentes">
        <h2 className="text-lg font-semibold">Perguntas frequentes</h2>
        <div className="mt-3 divide-y divide-wtx-border/60 rounded-panel border border-wtx-border bg-wtx-surface">
          {FAQ.map(([q, a]) => (
            <details key={q} className="group p-4"><summary className="cursor-pointer list-none font-medium marker:hidden">{q}</summary><p className="mt-2 text-sm text-wtx-muted">{a}</p></details>
          ))}
        </div>
      </section>
    </div>
  );
}
