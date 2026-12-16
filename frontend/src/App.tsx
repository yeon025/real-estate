import { Navigate, Route, HashRouter, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import { ApartmentProvider } from "./context/ApartmentContext";
import { LoginPage } from "./pages/LoginPage";
import { AuthCallbackPage } from "./pages/AuthCallbackPage";
import { DashboardPage } from "./pages/DashboardPage";
import { TransactionsPage } from "./pages/TransactionsPage";
import { OfficialValuePage } from "./pages/OfficialValuePage";
import { AiAnalysisPage } from "./pages/AiAnalysisPage";
import { AdminDashboardPage } from "./admin/pages/AdminDashboardPage";
import { DataStatusPage } from "./admin/pages/DataStatusPage";
import { CollectionPage } from "./admin/pages/CollectionPage";
import { HistoryPage } from "./admin/pages/HistoryPage";
import { ApiPage } from "./admin/pages/ApiPage";
import { AdminSettingsPage } from "./admin/pages/AdminSettingsPage";

function RequireAuth({ children }: { children: React.ReactElement }) {
  const { isAuthenticated, loading } = useAuth();
  if (loading) return null;
  return isAuthenticated ? children : <Navigate to="/login" replace />;
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/auth/callback" element={<AuthCallbackPage />} />
      <Route
        path="/dashboard"
        element={
          <RequireAuth>
            <DashboardPage />
          </RequireAuth>
        }
      />
      <Route
        path="/transactions"
        element={
          <RequireAuth>
            <TransactionsPage />
          </RequireAuth>
        }
      />
      <Route
        path="/official-value"
        element={
          <RequireAuth>
            <OfficialValuePage />
          </RequireAuth>
        }
      />
      <Route
        path="/ai-analysis"
        element={
          <RequireAuth>
            <AiAnalysisPage />
          </RequireAuth>
        }
      />
      <Route
        path="/admin"
        element={<Navigate to="/admin/dashboard" replace />}
      />
      <Route
        path="/admin/dashboard"
        element={
          <RequireAuth>
            <AdminDashboardPage />
          </RequireAuth>
        }
      />
      <Route
        path="/admin/status"
        element={
          <RequireAuth>
            <DataStatusPage />
          </RequireAuth>
        }
      />
      <Route
        path="/admin/collect"
        element={
          <RequireAuth>
            <CollectionPage />
          </RequireAuth>
        }
      />
      <Route
        path="/admin/history"
        element={
          <RequireAuth>
            <HistoryPage />
          </RequireAuth>
        }
      />
      <Route
        path="/admin/api"
        element={
          <RequireAuth>
            <ApiPage />
          </RequireAuth>
        }
      />
      <Route
        path="/admin/settings"
        element={
          <RequireAuth>
            <AdminSettingsPage />
          </RequireAuth>
        }
      />
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  );
}

function App() {
  return (
    <AuthProvider>
      <ApartmentProvider>
        <HashRouter>
          <AppRoutes />
        </HashRouter>
      </ApartmentProvider>
    </AuthProvider>
  );
}

export default App;
