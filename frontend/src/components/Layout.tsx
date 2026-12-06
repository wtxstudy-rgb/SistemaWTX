import { LogOut, Menu, ShieldCheck, X } from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth";
import { MENU } from "../menu";
import Logo from "./Logo";

const ROLE_LABEL: Record<string, string> = {
  admin: "Administrador",
  manager: "Gerente",
  staff: "Funcionário",
  viewer: "Visualizador",
};

export default function Layout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const navItems = user?.is_platform_admin
    ? [{ path: "/admin-wtx", label: "Admin WTX", icon: ShieldCheck, phase: 1 }]
    : MENU;

  const sidebar = (
    <nav className="flex h-full flex-col">
      <div className="px-5 py-5">
        <Logo />
      </div>
      <ul className="flex-1 space-y-0.5 overflow-y-auto px-3 pb-4">
        {navItems.map(({ path, label, icon: Icon, phase }) => (
          <li key={path}>
            <NavLink
              to={path}
              end={path === "/"}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${
                  isActive
                    ? "bg-wtx-blue/15 text-white"
                    : "text-wtx-muted hover:bg-wtx-raised hover:text-wtx-text"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <Icon size={18} className={isActive ? "text-wtx-blue-hover" : ""} />
                  <span className="flex-1 truncate">{label}</span>
                  {phase > 1 && <span className="rounded bg-wtx-raised px-1.5 py-0.5 text-[10px] text-wtx-muted">F{phase}</span>}
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className="border-t border-wtx-border p-4">
        <div className="mb-3 min-w-0">
          <div className="truncate text-sm font-medium">{user?.email}</div>
          <div className="truncate text-xs text-wtx-muted">
            {user?.is_platform_admin ? "Superadministrador WTX" : `${ROLE_LABEL[user?.role ?? ""] ?? ""} · ${user?.company_name ?? ""}`}
          </div>
        </div>
        <button className="btn-ghost w-full" onClick={() => void logout()}>
          <LogOut size={16} /> Sair
        </button>
      </div>
    </nav>
  );

  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 border-r border-wtx-border bg-wtx-surface lg:block">{sidebar}</aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 border-r border-wtx-border bg-wtx-surface animate-fade-in">{sidebar}</aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-wtx-border bg-wtx-surface px-4 py-3 lg:hidden">
          <button className="btn-ghost !p-2" onClick={() => setOpen((v) => !v)} aria-label="Abrir menu">
            {open ? <X size={20} /> : <Menu size={20} />}
          </button>
          <Logo size={28} />
        </header>
        <main className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8">
          <div className="mx-auto max-w-6xl animate-fade-in">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
