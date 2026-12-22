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
import { UserManagementPage } from "./admin/pages/UserManagementPage";
import { CollectionPage } from "./admin/pages/CollectionPage";
import { HistoryPage } from "./admin/pages/HistoryPage";
import { ApiPage } from "./admin/pages/ApiPage";
import { AdminSettingsPage } from "./admin/pages/AdminSettingsPage";

// 대시보드/실거래/공시가/AI분석: 로그인 사용자뿐 아니라 게스트도 들어갈 수 있다.
function RequireAuth({ children }: { children: React.ReactElement }) {
  const { isAuthenticated, isGuest, loading } = useAuth();
  if (loading) return null;
  return isAuthenticated || isGuest ? children : <Navigate to="/login" replace />;
}

// 관리자 영역: 게스트는 토큰이 없어 관리자 API가 전부 401/403이 되므로, 여기엔 들여보내지 않는다.
function RequireAdminAuth({ children }: { children: React.ReactElement }) {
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
          <RequireAdminAuth>
            <AdminDashboardPage />
          </RequireAdminAuth>
        }
      />
      <Route
        path="/admin/status"
        element={
          <RequireAdminAuth>
            <DataStatusPage />
          </RequireAdminAuth>
        }
      />
      <Route
        path="/admin/users"
        element={
          <RequireAdminAuth>
            <UserManagementPage />
          </RequireAdminAuth>
        }
      />
      <Route
        path="/admin/collect"
        element={
          <RequireAdminAuth>
            <CollectionPage />
          </RequireAdminAuth>
        }
      />
      <Route
        path="/admin/history"
        element={
          <RequireAdminAuth>
            <HistoryPage />
          </RequireAdminAuth>
        }
      />
      <Route
        path="/admin/api"
        element={
          <RequireAdminAuth>
            <ApiPage />
          </RequireAdminAuth>
        }
      />
      <Route
        path="/admin/settings"
        element={
          <RequireAdminAuth>
            <AdminSettingsPage />
          </RequireAdminAuth>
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
