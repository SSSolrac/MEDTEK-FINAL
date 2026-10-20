import { useState, type FormEvent } from "react";
import {
  Link,
  Navigate,
  NavLink,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  LoaderCircle,
} from "lucide-react";
import { previewAuth } from "../services/config";
import { useAuth } from "../services/auth";

export default function AuthPage({ mode }: { mode: "login" | "signup" }) {
  const signup = mode === "signup";
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const from =
    typeof location.state?.from === "string" ? location.state.from : "/";
  const destination =
    from.startsWith("/") &&
    !from.startsWith("//") &&
    !/^\/(login|signup)(\/|\?|$)/.test(from)
      ? from
      : "/";
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError("");
    if (signup && !name.trim()) {
      setError("Enter your full name.");
      return;
    }
    if (signup && password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      if (signup) {
        await auth.signup(name.trim(), email.trim(), password);
        setPassword("");
        setConfirm("");
        setSuccess(true);
      } else {
        await auth.login(email.trim(), password);
        setPassword("");
        navigate(destination, { replace: true });
      }
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to submit. Please try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  if (auth.user) return <Navigate to={destination} replace />;
  return (
    <main className="auth-page">
      <section
        className="auth-intro"
        aria-label="MedTek Decision Support System"
      >
        <div className="auth-company">MEDTEK PHILIPPINES INC.</div>
        <div className="auth-intro-content">
          <span className="auth-kicker">DECISION SUPPORT SYSTEM</span>
          <h2>
            Clear evidence.
            <br />
            Informed decisions.
          </h2>
          <p>Sales forecasting and distribution planning in one workspace.</p>
          <ol className="auth-workflow">
            <li>
              <span>01</span>Forecast sales
            </li>
            <li>
              <span>02</span>Compare distribution models
            </li>
            <li>
              <span>03</span>Evaluate cost and service
            </li>
          </ol>
        </div>
        <div className="auth-intro-footer">Planning with confidence.</div>
      </section>
      <section className="auth-form-panel">
        <div className="auth-form-wrap">
          <img
            className="auth-logo"
            src="/images/medtek-logo-transparent-v2.png"
            alt="MedTek"
            width="738"
            height="360"
          />
          {success ? (
            <div className="auth-success" role="status">
              <CheckCircle2 size={28} />
              <h1>Sign-up successful</h1>
              <p>Continue to sign in to your account.</p>
              <Link
                className="primary full"
                to="/login"
                state={{ from: destination }}
              >
                Go to login <ArrowRight size={16} />
              </Link>
            </div>
          ) : (
            <>
              <nav className="auth-tabs" aria-label="Account access">
                <NavLink to="/login" state={{ from: destination }}>
                  Login
                </NavLink>
                <NavLink to="/signup" state={{ from: destination }}>
                  Sign up
                </NavLink>
              </nav>
              <h1>{signup ? "Create your account" : "Welcome back"}</h1>
              <p className="auth-subtitle">
                {previewAuth
                  ? signup
                    ? "Preview access only. No account will be created."
                    : "Enter any username and password to preview the workspace."
                  : signup
                    ? "Join the MedTek planning workspace."
                    : "Sign in to your MedTek workspace."}
              </p>
              <form onSubmit={submit} aria-label={signup ? "Sign up" : "Login"}>
                {signup && (
                  <label>
                    Full name
                    <input
                      name="name"
                      autoComplete="name"
                      required
                      maxLength={120}
                      value={name}
                      disabled={busy}
                      onChange={(e) => setName(e.target.value)}
                    />
                  </label>
                )}
                <label>
                  {previewAuth ? "Email or username" : "Email address"}
                  <input
                    name="email"
                    type={previewAuth ? "text" : "email"}
                    autoComplete={previewAuth ? "off" : "email"}
                    required
                    value={email}
                    disabled={busy}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </label>
                <label htmlFor="password">Password</label>
                <div className="password-input">
                  <input
                    id="password"
                    name="password"
                    type={visible ? "text" : "password"}
                    autoComplete={
                      previewAuth
                        ? "off"
                        : signup
                          ? "new-password"
                          : "current-password"
                    }
                    required
                    minLength={signup && !previewAuth ? 8 : undefined}
                    value={password}
                    disabled={busy}
                    onChange={(e) => setPassword(e.target.value)}
                    aria-describedby={signup ? "password-help" : undefined}
                  />
                  <button
                    type="button"
                    aria-label={visible ? "Hide password" : "Show password"}
                    aria-pressed={visible}
                    onClick={() => setVisible(!visible)}
                  >
                    {visible ? <EyeOff size={17} /> : <Eye size={17} />}
                  </button>
                </div>
                {signup && (
                  <>
                    <p id="password-help" className="password-help">
                      {previewAuth
                        ? "Any password is accepted."
                        : "At least 8 characters."}
                    </p>
                    <label>
                      Confirm password
                      <input
                        name="confirmPassword"
                        type={visible ? "text" : "password"}
                        autoComplete="new-password"
                        required
                        value={confirm}
                        disabled={busy}
                        onChange={(e) => setConfirm(e.target.value)}
                      />
                    </label>
                  </>
                )}
                {(error || auth.error) && (
                  <p className="form-error" role="alert">
                    {error || auth.error}
                  </p>
                )}
                <button
                  className="primary full auth-submit"
                  disabled={busy || auth.loading}
                >
                  {busy ? (
                    <>
                      <LoaderCircle size={16} className="spin" />
                      {signup ? "Creating account…" : "Signing in…"}
                    </>
                  ) : auth.loading ? (
                    "Checking session…"
                  ) : (
                    <>
                      {signup
                        ? previewAuth
                          ? "Enter workspace"
                          : "Create account"
                        : "Login"}
                      <ArrowRight size={16} />
                    </>
                  )}
                </button>
              </form>
              <p className="auth-switch">
                {signup ? "Already have an account?" : "New to the workspace?"}{" "}
                <Link
                  to={signup ? "/login" : "/signup"}
                  state={{ from: destination }}
                >
                  {signup ? "Login" : "Create an account"}
                </Link>
              </p>
            </>
          )}
        </div>
        <div className="auth-footer">
          MedTek Philippines Inc. · Decision Support System
        </div>
      </section>
    </main>
  );
}
