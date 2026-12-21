import { Loader2 } from "lucide-react";
import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { MENU } from "./menu";
import Login from "./pages/Login";
const Appointments = lazy(() => import("./pages/Appointments"));
const ComingSoon = lazy(() => import("./pages/ComingSoon"));
const CRM = lazy(() => import("./pages/CRM"));
const Customers = lazy(() => import("./pages/Customers"));
const OpenRouterCallback = lazy(() => import("./pages/OpenRouterCallback"));
const PasswordReset = lazy(() => import("./pages/PasswordReset"));
const ConfirmEmail = lazy(() => import("./pages/ConfirmEmail"));
const Terms = lazy(() => import("./pages/Terms"));
const Privacy = lazy(() => import("./pages/Privacy"));
const Phase4 = lazy(() => import("./pages/Phase4"));
const Billing = lazy(() => import("./pages/Billing"));
const Integrations = lazy(() => import("./pages/Integrations"));
const PlatformBilling = lazy(() => import("./pages/PlatformBilling"));
const Settings = lazy(() => import("./pages/Settings"));
const Messages = lazy(() => import("./pages/Messages"));
const Overview = lazy(() => import("./pages/Overview"));
const AIChat = lazy(() => import("./pages/AIChat"));
const AIControl = lazy(() => import("./pages/AIControl"));
const Intelligence = lazy(() => import("./pages/Intelligence"));
const Plans = lazy(() => import("./pages/Plans"));
const SitePage = lazy(() => import("./pages/Site"));

function RequireAuth({ children }: { children: JSX.Element }) {
  const { user, loading } = useAuth();
  if (loading) {
    return <div className="flex h-full items-center justify-center text-wtx-muted"><Loader2 className="animate-spin" /></div>;
  }
  return user ? children : <Navigate to="/login" replace />;
}

function HomeRoute() {
  const { user } = useAuth();
  if (user?.is_platform_admin) return <Navigate to="/admin-wtx" replace />;
  return <Overview />;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Suspense fallback={<Spinner />}>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/recuperar-senha" element={<PasswordReset />} />
          <Route path="/confirmar-email" element={<ConfirmEmail />} />
          <Route path="/termos" element={<Terms />} />
          <Route path="/privacidade" element={<Privacy />} />
          <Route path="/conectar-ia" element={<OpenRouterCallback />} />
          <Route element={<RequireAuth><Layout /></RequireAuth>}>
            <Route index element={<HomeRoute />} />
            <Route path="/configuracoes" element={<Settings />} />
            <Route path="/clientes" element={<Customers />} />
            <Route path="/mensagens" element={<Messages />} />
            <Route path="/crm" element={<CRM />} />
            <Route path="/agendamentos" element={<Appointments />} />
            <Route path="/ai-chat" element={<AIChat />} />
            <Route path="/ai-control" element={<AIControl />} />
            <Route path="/atendimento" element={<Phase4 />} />
            <Route path="/automacoes" element={<Phase4 />} />
            <Route path="/bi" element={<Phase4 />} />
            <Route path="/conhecimento" element={<Phase4 />} />
            <Route path="/integracoes" element={<Integrations />} />
            <Route path="/meu-site" element={<SitePage />} />
            <Route path="/plano" element={<Billing />} />
            <Route path="/planos" element={<Plans />} />
            <Route path="/admin-wtx" element={<PlatformBilling />} />
            <Route path="/admin/inteligencia" element={<Intelligence />} />
            {MENU.filter((m) => m.phase > 1 && !["/atendimento", "/automacoes", "/bi", "/conhecimento", "/plano", "/planos", "/integracoes"].includes(m.path)).map((m) => (
              <Route key={m.path} path={m.path} element={<ComingSoon />} />
            ))}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
        </Suspense>
      </AuthProvider>
    </BrowserRouter>
  );
}
