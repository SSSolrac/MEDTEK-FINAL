import { lazy, Suspense, type ReactNode } from "react";
import { Route, Routes, Link, Navigate } from "react-router-dom";
import AuthPage from "./pages/Auth";
import { RequireAuth } from "./services/auth";
import AppShell from "./components/AppShell";
import Overview from "./pages/Overview";
const SalesForecast = lazy(() => import("./pages/SalesForecast"));
const DistributionModels = lazy(() => import("./pages/DistributionModels"));
const Simulation = lazy(() => import("./pages/Simulation"));
const ScenarioComparison = lazy(() => import("./pages/ScenarioComparison"));
const DecisionSupport = lazy(() => import("./pages/DecisionSupport"));
const HistoricalAnalytics = lazy(() => import("./pages/HistoricalAnalytics"));
const DataManagement = lazy(() => import("./pages/DataManagement"));

function PageLoading() {
  return (
    <div className="state" role="status" aria-live="polite">
      Loading page…
    </div>
  );
}

function LazyPage({ children }: { children: ReactNode }) {
  return <Suspense fallback={<PageLoading />}>{children}</Suspense>;
}
export default function App() {
  return (
    <Routes>
      <Route path="login" element={<AuthPage key="login" mode="login" />} />
      <Route path="signup" element={<AuthPage key="signup" mode="signup" />} />
      <Route
        path="forgot-password"
        element={<AuthPage key="recover" mode="recover" />}
      />
      <Route
        path="reset-password"
        element={<AuthPage key="reset" mode="reset" />}
      />
      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          <Route index element={<Overview />} />
          <Route
            path="forecast"
            element={
              <LazyPage>
                <SalesForecast />
              </LazyPage>
            }
          />
          <Route
            path="models"
            element={
              <LazyPage>
                <DistributionModels />
              </LazyPage>
            }
          />
          <Route
            path="simulation"
            element={
              <LazyPage>
                <Simulation />
              </LazyPage>
            }
          />
          <Route
            path="comparison"
            element={
              <LazyPage>
                <ScenarioComparison />
              </LazyPage>
            }
          />
          <Route
            path="decision"
            element={
              <LazyPage>
                <DecisionSupport />
              </LazyPage>
            }
          />
          <Route
            path="historical"
            element={
              <LazyPage>
                <HistoricalAnalytics />
              </LazyPage>
            }
          />
          <Route
            path="data-management"
            element={
              <LazyPage>
                <DataManagement />
              </LazyPage>
            }
          />
          <Route
            path="*"
            element={
              <div className="state">
                <h1>Page not found</h1>
                <Link to="/">Return to Overview</Link>
              </div>
            }
          />
        </Route>
      </Route>
    </Routes>
  );
}
