import { Loader2 } from "lucide-react";
import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { MENU } from "./menu";
import Appointments from "./pages/Appointments";
import ComingSoon from "./pages/ComingSoon";
import CRM from "./pages/CRM";
import Customers from "./pages/Customers";
import Login from "./pages/Login";
import OpenRouterCallback from "./pages/OpenRouterCallback";
import PasswordReset from "./pages/PasswordReset";
import Phase4 from "./pages/Phase4";
import Billing from "./pages/Billing";
import Integrations from "./pages/Integrations";
import PlatformBilling from "./pages/PlatformBilling";
const Overview = lazy(() => import("./pages/Overview"));
const AIChat = lazy(() => import("./pages/AIChat"));
const AIControl = lazy(() => import("./pages/AIControl"));
import Settings from "./pages/Settings";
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
  return <Suspense fallback={<Spinner />}><Overview /></Suspense>;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/recuperar-senha" element={<PasswordReset />} />
          <Route path="/conectar-ia" element={<OpenRouterCallback />} />
          <Route element={<RequireAuth><Layout /></RequireAuth>}>
            <Route index element={<HomeRoute />} />
            <Route path="/configuracoes" element={<Settings />} />
            <Route path="/clientes" element={<Customers />} />
            <Route path="/crm" element={<CRM />} />
            <Route path="/agendamentos" element={<Appointments />} />
            <Route path="/ai-chat" element={<Suspense fallback={<Spinner />}><AIChat /></Suspense>} />
            <Route path="/ai-control" element={<Suspense fallback={<Spinner />}><AIControl /></Suspense>} />
            <Route path="/atendimento" element={<Phase4 />} />
            <Route path="/automacoes" element={<Phase4 />} />
            <Route path="/bi" element={<Phase4 />} />
            <Route path="/conhecimento" element={<Phase4 />} />
            <Route path="/integracoes" element={<Integrations />} />
            <Route path="/meu-site" element={<Suspense fallback={<Spinner />}><SitePage /></Suspense>} />
            <Route path="/plano" element={<Billing />} />
            <Route path="/planos" element={<Suspense fallback={<Spinner />}><Plans /></Suspense>} />
            <Route path="/admin-wtx" element={<PlatformBilling />} />
            <Route path="/admin/inteligencia" element={<Suspense fallback={<Spinner />}><Intelligence /></Suspense>} />
            {MENU.filter((m) => m.phase > 1 && !["/atendimento", "/automacoes", "/bi", "/conhecimento", "/plano", "/planos", "/integracoes"].includes(m.path)).map((m) => (
              <Route key={m.path} path={m.path} element={<ComingSoon />} />
            ))}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
