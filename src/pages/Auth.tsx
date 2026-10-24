import { AuthBackdrop } from "../components/AuthBackdrop";
import { Tekky } from "../components/Tekky";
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
  Mail,
  LockKeyhole,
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
    <main className={`auth-page auth-centered${signup ? " auth-signup" : ""}`}>
      <AuthBackdrop />
      <section className="auth-form-panel" aria-label="Account access">
        <header className="auth-brand-header">
          <img
            className="auth-logo"
            src="/images/medtek-logo-transparent-v2.png"
            alt="MedTek"
            width="738"
            height="360"
          />
          <span>DECISION SUPPORT WORKSPACE</span>
        </header>
        <div className="auth-form-wrap">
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
            <div className="auth-card">
              <nav className="auth-tabs" aria-label="Account access">
                <NavLink to="/login" state={{ from: destination }}>
                  Login
                </NavLink>
                <NavLink to="/signup" state={{ from: destination }}>
                  Sign up
                </NavLink>
              </nav>
              <h1>
                {signup ? "Create your account" : "Welcome back to MEDTEK!"}
              </h1>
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
                  <div className="auth-field-input">
                    <Mail
                      className="auth-input-icon"
                      size={17}
                      aria-hidden="true"
                    />
                    <input
                      name="email"
                      placeholder={
                        previewAuth
                          ? "Enter your email or username"
                          : "name@company.com"
                      }
                      type={previewAuth ? "text" : "email"}
                      autoComplete={previewAuth ? "off" : "email"}
                      required
                      value={email}
                      disabled={busy}
                      onChange={(e) => setEmail(e.target.value)}
                    />
                  </div>
                </label>
                <div className="auth-password-field">
                  <label htmlFor="password">Password</label>
                  <div className="password-input">
                    <LockKeyhole
                      className="auth-input-icon"
                      size={17}
                      aria-hidden="true"
                    />
                    <input
                      id="password"
                      name="password"
                      placeholder={signup ? undefined : "Enter your password"}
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
                    <p id="password-help" className="password-help">
                      {previewAuth
                        ? "Any password is accepted."
                        : "At least 8 characters."}
                    </p>
                  )}
                </div>
                {signup && (
                  <label className="auth-confirm-field">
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
            </div>
          )}
          <div className="auth-mascot-note" aria-hidden="true">
            <Tekky />
            <span>
              <strong>Hi, I’m Tekky.</strong>
              <br />
              Your planning companion.
            </span>
          </div>
        </div>
      </section>
      <footer className="auth-footer">
        <span>MEDTEK PHILIPPINES INC.</span>
        <span>Sales forecasting &amp; distribution planning</span>
      </footer>
    </main>
  );
}
