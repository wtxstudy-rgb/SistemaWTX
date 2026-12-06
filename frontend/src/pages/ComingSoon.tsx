import { useLocation } from "react-router-dom";
import { MENU } from "../menu";

export default function ComingSoon() {
  const { pathname } = useLocation();
  const item = MENU.find((m) => m.path === pathname);
  if (!item) return <div className="text-wtx-muted">Página não encontrada.</div>;
  const Icon = item.icon;

  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center text-center">
      <div className="mb-4 rounded-2xl border border-wtx-border bg-wtx-surface p-4">
        <Icon size={28} className="text-wtx-blue-hover" />
      </div>
      <h1 className="text-xl font-semibold">{item.label}</h1>
      <p className="mt-2 max-w-md text-sm text-wtx-muted">{item.description}</p>
      <p className="mt-4 rounded-full border border-wtx-border px-3 py-1 text-xs text-wtx-muted">
        Entrega prevista na Fase {item.phase} do roadmap
      </p>
    </div>
  );
}
