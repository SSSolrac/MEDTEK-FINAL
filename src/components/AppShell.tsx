import { useEffect, useState } from "react";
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
  Clock3,
  LogOut,
} from "lucide-react";
import { AnalysisProvider } from "../services/state";
import { useAuth } from "../services/auth";
import { PageHeaderControlsContext } from "./ui";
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
const philippineDate = new Intl.DateTimeFormat("en-PH", {
  timeZone: "Asia/Manila",
  month: "long",
  day: "numeric",
  year: "numeric",
});
const philippineTime = new Intl.DateTimeFormat("en-PH", {
  timeZone: "Asia/Manila",
  hour: "numeric",
  minute: "2-digit",
  second: "2-digit",
  hour12: true,
});
function PhilippineClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const date = philippineDate.format(now),
    time = philippineTime.format(now);
  const label = `Philippine Time (PHT): ${date}, ${time}`;
  return (
    <div
      className="sidebar-clock"
      role="timer"
      aria-live="off"
      aria-label={label}
      title={label}
    >
      <Clock3 size={18} aria-hidden="true" />
      <div className="sidebar-clock-copy">
        <strong>Philippine Time (PHT)</strong>
        <time dateTime={now.toISOString()}>
          <span>{date}</span>
          <span>{time}</span>
        </time>
      </div>
    </div>
  );
}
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
          <PhilippineClock />
          <button
            className="collapse-button"
            onClick={() => setCollapsed(!collapsed)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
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
        <main id="main">
          {logoutError && (
            <p className="form-error" role="alert">
              {logoutError}
            </p>
          )}
          <PageHeaderControlsContext.Provider
            value={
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
            }
          >
            <AnalysisProvider key={user?.id}>
              <Outlet />
            </AnalysisProvider>
          </PageHeaderControlsContext.Provider>
        </main>
        <footer>
          MEDTEK PHILIPPINES INC.
          <span>Simulation-based Decision Support System</span>
        </footer>
      </div>
    </div>
  );
}
