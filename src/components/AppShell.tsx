import { useState } from "react";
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
  ChevronRight,
  LogOut,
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
      { to: "/forecast", label: "Sales Forecast", icon: ChartNoAxesCombined },
    ],
  },
  {
    label: "SIMULATION",
    items: [
      { to: "/models", label: "Distribution Models", icon: Network },
      { to: "/simulation", label: "Simulation", icon: Play },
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
      { to: "/assumptions", label: "Data & Assumptions", icon: Database },
      { to: "/data-management", label: "Data Management", icon: Database },
    ],
  },
];
export default function AppShell() {
  const [collapsed, setCollapsed] = useState(false);
  const { user, logout } = useAuth();
  const [signingOut, setSigningOut] = useState(false);
  const [logoutError, setLogoutError] = useState("");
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
              src="/images/medtek-logo.png"
              alt="MedTek"
              width="738"
              height="360"
            />
          </span>
          <span className="brand-description">Decision Support System</span>
        </Link>
        <nav aria-label="Main navigation">
          {groups.map((g) => (
            <div className="nav-group" key={g.label}>
              <div className="nav-label">{g.label}</div>
              {g.items.map(({ to, label, icon: Icon }) => (
                <NavLink
                  end={to === "/"}
                  aria-label={label}
                  title={label}
                  key={to}
                  to={to}
                >
                  <Icon size={18} />
                  <span>{label}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="workspace">
            <div className="workspace-avatar">M</div>
            <div>
              <strong>MedTek Philippines Inc.</strong>
              <small>Planning workspace</small>
            </div>
          </div>
          <button
            className="collapse-button"
            onClick={() => setCollapsed(!collapsed)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <PanelLeftOpen size={18} />
            ) : (
              <>
                <PanelLeftClose size={18} />
                <span>Collapse sidebar</span>
              </>
            )}
          </button>
        </div>
      </aside>
      <div className="main-shell">
        <div className="topbar">
          <div>
            Workspace <ChevronRight size={14} />
            <strong>Distribution planning</strong>
          </div>
          <div className="account-menu">
            <span>{user?.name}</span>
            <button
              className="secondary"
              onClick={signOut}
              disabled={signingOut}
            >
              <LogOut size={15} />
              {signingOut ? "Signing out…" : "Sign out"}
            </button>
          </div>
        </div>
        <main id="main">
          {logoutError && (
            <p className="form-error" role="alert">
              {logoutError}
            </p>
          )}
          <AnalysisProvider key={user?.id}>
            <Outlet />
          </AnalysisProvider>
        </main>
        <footer>
          MEDTEK PHILIPPINES INC.
          <span>Simulation-based Decision Support System</span>
        </footer>
      </div>
    </div>
  );
}
