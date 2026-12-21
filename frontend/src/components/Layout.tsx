import { BrainCircuit, LogOut, Menu, ShieldCheck, X } from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../auth";
import { MENU } from "../menu";
import EmailBanner from "./EmailBanner";
import TermsGate from "./TermsGate";
import Logo from "./Logo";
import { Spinner } from "./ui";
import TokenWidget from "./TokenWidget";

const ROLE_LABEL: Record<string, string> = {
  admin: "Administrador",
  manager: "Gerente",
  staff: "Funcionário",
  viewer: "Visualizador",
};

function initials(email?: string) {
  return (email ?? "?").slice(0, 2).toUpperCase();
}

export default function Layout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const navItems = user?.is_platform_admin ? [{ path: "/admin-wtx", label: "Admin WTX", icon: ShieldCheck }, { path: "/admin/inteligencia", label: "Inteligência", icon: BrainCircuit }] : MENU;

  // fecha o menu móvel ao trocar de página
  useEffect(() => setOpen(false), [pathname]);

  // Barra de baixo (só no celular): os 4 destinos mais usados + "Menu" com o resto, ao alcance do polegar.
  const QUICK = ["/", "/crm", "/ai-chat", "/clientes"];
  const quick = QUICK.map((p) => navItems.find((n) => n.path === p)).filter((n): n is (typeof navItems)[number] => Boolean(n));
  const SHORT: Record<string, string> = { "/crm": "Funil", "/ai-chat": "Assistente", "/": "Início" };

  const sidebar = (
    <nav className="flex h-full flex-col" aria-label="Menu principal">
      <div className="px-5 pb-4 pt-5">
        <Logo />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
      <ul className="space-y-0.5 px-3 pb-4">
        {navItems.map(({ path, label, icon: Icon }) => (
          <li key={path}>
            <NavLink
              to={path}
              end={path === "/"}
              className={({ isActive }) =>
                `group relative flex items-center gap-3 rounded-ctl px-3 py-2 text-sm transition-colors ${
                  isActive ? "bg-wtx-raised font-medium text-white" : "text-wtx-muted hover:bg-wtx-raised/60 hover:text-wtx-text"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  {/* o arco do logotipo, como marca do item ativo */}
                  <span
                    aria-hidden
                    className={`absolute -left-3 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-wtx-blue transition-opacity ${isActive ? "opacity-100" : "opacity-0"}`}
                  />
                  <Icon size={18} className={isActive ? "text-wtx-blue-text" : ""} aria-hidden />
                  <span className="flex-1 truncate">{label}</span>
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
      {!user?.is_platform_admin && <TokenWidget />}
      </div>
      <div className="shrink-0 border-t border-wtx-border/70 p-3">
        <div className="flex items-center gap-3 rounded-ctl px-2 py-2">
          <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-wtx-raised text-xs font-semibold text-wtx-blue-text" aria-hidden>
            {initials(user?.email)}
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium">{user?.email}</div>
            <div className="truncate text-xs text-wtx-muted">
              {user?.is_platform_admin ? "Superadministrador WTX" : [ROLE_LABEL[user?.role ?? ""], user?.company_name].filter(Boolean).join(" · ")}
            </div>
          </div>
          <button className="btn-ghost !p-2" onClick={() => void logout()} aria-label="Sair" title="Sair">
            <LogOut size={16} />
          </button>
        </div>
      </div>
    </nav>
  );

  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 border-r border-wtx-border/70 bg-wtx-surface lg:block">{sidebar}</aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-[min(18rem,86vw)] animate-fade-in border-r border-wtx-border bg-wtx-surface">{sidebar}</aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-wtx-border/70 bg-wtx-surface px-4 py-3 lg:hidden">
          <button className="btn-ghost !p-2" onClick={() => setOpen((v) => !v)} aria-label={open ? "Fechar menu" : "Abrir menu"} aria-expanded={open}>
            {open ? <X size={20} /> : <Menu size={20} />}
          </button>
          <Logo size={28} />
        </header>
        <EmailBanner />
        <TermsGate />
        <main className="flex-1 overflow-y-auto p-4 sm:p-6 lg:px-10 lg:py-8">
          <div className="mx-auto h-full max-w-[72rem]">
            <Suspense fallback={<Spinner />}>
              <Outlet />
            </Suspense>
          </div>
        </main>
        <nav
          aria-label="Atalhos"
          className="grid shrink-0 border-t border-wtx-border/70 bg-wtx-surface pb-[env(safe-area-inset-bottom)] lg:hidden"
          style={{ gridTemplateColumns: `repeat(${quick.length + 1}, minmax(0, 1fr))` }}
        >
          {quick.map(({ path, label, icon: Icon }) => (
            <NavLink
              key={path}
              to={path}
              end={path === "/"}
              className={({ isActive }) =>
                `flex min-h-[3.25rem] flex-col items-center justify-center gap-0.5 px-1 text-[11px] leading-tight transition-colors ${
                  isActive ? "font-medium text-wtx-blue-text" : "text-wtx-muted active:text-wtx-text"
                }`
              }
            >
              <Icon size={20} aria-hidden />
              <span className="max-w-full truncate">{SHORT[path] ?? label}</span>
            </NavLink>
          ))}
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className="flex min-h-[3.25rem] flex-col items-center justify-center gap-0.5 px-1 text-[11px] leading-tight text-wtx-muted active:text-wtx-text"
          >
            <Menu size={20} aria-hidden />
            <span>Menu</span>
          </button>
        </nav>
      </div>
    </div>
  );
}
