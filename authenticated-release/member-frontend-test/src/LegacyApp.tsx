import { Route, Routes, Link, Navigate } from "react-router-dom";
import AuthPage from "./pages/Auth";
import { RequireAuth } from "./services/auth";
import AppShell from "./components/AppShell";
import Overview from "./pages/Overview";
import SalesForecast from "./pages/SalesForecast";
import DistributionModels from "./pages/DistributionModels";
import Simulation from "./pages/Simulation";
import ScenarioComparison from "./pages/ScenarioComparison";
import DecisionSupport from "./pages/DecisionSupport";
import HistoricalAnalytics from "./pages/HistoricalAnalytics";
import DataManagement from "./pages/DataManagement";
import DataAssumptions from "./pages/DataAssumptions";
export default function App() {
  return (
    <Routes>
      <Route path="login" element={<AuthPage key="login" mode="login" />} />
      <Route path="signup" element={<AuthPage key="signup" mode="signup" />} />
      <Route path="forgot-password" element={<AuthPage key="recover" mode="recover" />} />
      <Route path="reset-password" element={<AuthPage key="reset" mode="reset" />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          <Route index element={<Overview />} />
          <Route path="forecast" element={<SalesForecast />} />
          <Route path="models" element={<DistributionModels />} />
          <Route path="simulation" element={<Simulation />} />
          <Route path="comparison" element={<ScenarioComparison />} />
          <Route path="decision" element={<DecisionSupport />} />
          <Route path="historical" element={<HistoricalAnalytics />} />
          <Route path="assumptions" element={<DataAssumptions />} />
          <Route path="data-management" element={<DataManagement />} />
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
