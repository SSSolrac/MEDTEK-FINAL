import "../styles/signed-in.css";
import { useEffect, useState, type ReactNode } from "react";
import { NavLink, Outlet, Link } from "react-router-dom";
import {
  LayoutDashboard,
  ChartNoAxesCombined,
  Network,
  Play,
  Columns3,
  ClipboardCheck,
  History,
  Database,
  PanelLeftClose,
  PanelLeftOpen,
  LogOut,
  Moon,
  Sun,
} from "lucide-react";
import { AnalysisProvider } from "../services/state";
import { useAuth } from "../services/auth";
const groups = [
  {
    label: "OVERVIEW",
    items: [{ to: "/", label: "Overview", icon: LayoutDashboard }],
  },
  {
    label: "FORECASTING",
    items: [
      { to: "/forecast", label: "Demand Forecast", icon: ChartNoAxesCombined },
    ],
  },
  {
    label: "SIMULATION",
    items: [
      { to: "/models", label: "Distribution Models", icon: Network },
      { to: "/simulation", label: "Logistics Simulation", icon: Play },
    ],
  },
  {
    label: "DECISION SUPPORT",
    items: [
      { to: "/comparison", label: "Scenario Comparison", icon: Columns3 },
      { to: "/decision", label: "Decision Support", icon: ClipboardCheck },
    ],
  },
  {
    label: "SUPPORT",
    items: [
      { to: "/historical", label: "Historical Analytics", icon: History },
      { to: "/data-management", label: "Data Management", icon: Database },
    ],
  },
];

function preloadRoute(to: string) {
  switch (to) {
    case "/forecast":
      void import("../pages/SalesForecast");
      break;
    case "/models":
      void import("../pages/DistributionModels");
      break;
    case "/simulation":
      void import("../pages/Simulation");
      break;
    case "/comparison":
      void import("../pages/ScenarioComparison");
      break;
    case "/decision":
      void import("../pages/DecisionSupport");
      break;
    case "/historical":
      void import("../pages/HistoricalAnalytics");
      break;
    case "/data-management":
      void import("../pages/DataManagement");
      break;
  }
}

export default function AppShell({ integrated=false, header }: {integrated?: boolean; header?: ReactNode}) {
  const [collapsed, setCollapsed] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    try {
      return window.localStorage.getItem("medtek-theme") === "dark" ? "dark" : "light";
    } catch {
      return "light";
    }
  });
  const { user, logout } = useAuth();
  const [signingOut, setSigningOut] = useState(false);
  const [logoutError, setLogoutError] = useState("");
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
    try {
      window.localStorage.setItem("medtek-theme", theme);
    } catch {
      // Theme persistence is optional.
    }
  }, [theme]);
  async function signOut() {
    setSigningOut(true);
    setLogoutError("");
    try {
      await logout();
    } catch (e) {
      setLogoutError(e instanceof Error ? e.message : "Unable to sign out.");
    } finally {
      setSigningOut(false);
    }
  }
  return (
    <div className={`app ${collapsed ? "collapsed" : ""}`}>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <aside className="sidebar">
        <Link to="/" className="brand">
          <span className="brand-logo">
            <img
              src="/images/medtek-logo-official.png"
              alt="MedTek"
              width="745"
              height="362"
            />
          </span>
          <span className="brand-description">Decision Support System</span>
        </Link>
        <nav aria-label="Main navigation">
          {groups.map((g) => (
            <div className="nav-group" key={g.label}>
              <div className="nav-label">{g.label}</div>
              {g.items.filter(({ to }) => !integrated || to !== "/data-management").map(({ to, label, icon: Icon }) => (
                <NavLink
                  end={to === "/"}
                  aria-label={label}
                  title={label}
                  key={to}
                  to={to}
                  onPointerEnter={() => preloadRoute(to)}
                  onFocus={() => preloadRoute(to)}
                >
                  <Icon size={18} />
                  <span>{label}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <button
            className="sidebar-signout"
            onClick={signOut}
            disabled={signingOut}
            aria-label={signingOut ? "Signing out" : "Sign out"}
            title={signingOut ? "Signing out" : "Sign out"}
          >
            <LogOut size={17} aria-hidden="true" />
            <span>{signingOut ? "Signing out…" : "Sign out"}</span>
          </button>
          <button
            className="theme-toggle"
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            aria-label={
              theme === "dark" ? "Switch to light mode" : "Switch to dark mode"
            }
            title={
              theme === "dark" ? "Switch to light mode" : "Switch to dark mode"
            }
            aria-pressed={theme === "dark"}
          >
            {theme === "dark" ? (
              <Sun size={17} aria-hidden="true" />
            ) : (
              <Moon size={17} aria-hidden="true" />
            )}
            <span>{theme === "dark" ? "Light mode" : "Dark mode"}</span>
          </button>
          <button
            className="collapse-button"
            onClick={() => setCollapsed(!collapsed)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
          >
            {collapsed ? (
              <PanelLeftOpen size={18} />
            ) : (
              <PanelLeftClose size={18} />
            )}
          </button>
        </div>
      </aside>
      <div className="main-shell">
        {header}
        <main id="main">
          {logoutError && (
            <p className="form-error" role="alert">
              {logoutError}
            </p>
          )}
          {integrated ? <Outlet /> : <AnalysisProvider key={user?.id}><Outlet /></AnalysisProvider>}
        </main>
        <footer>
          MEDTEK PHILIPPINES INC.
          <span>Simulation-based Decision Support System</span>
        </footer>
      </div>
    </div>
  );
}
