import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  ChartNoAxesCombined,
  Network,
  Layers3,
  CheckCircle2,
  Eye,
  EyeOff,
  LoaderCircle,
  Mail,
  LockKeyhole,
} from "lucide-react";
import AuthWaves from "../components/auth/AuthWaves";
import { previewAuth } from "../services/config";
import { useAuth } from "../services/auth";

export default function AuthPage({ mode }: { mode: "login" | "signup" | "recover" | "reset" }) {
  const signup = mode === "signup";
  const recovery = mode === "recover";
  const reset = mode === "reset";
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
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
    if (reset && password !== confirmPassword) {
      setError("The passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      if (recovery) {
        await auth.requestPasswordRecovery(email.trim());
        setSuccess(true);
      } else if (reset) {
        await auth.completePasswordRecovery(password);
        setPassword("");
        setConfirmPassword("");
        setSuccess(true);
      } else if (signup) {
        await auth.signup(name.trim(), email.trim());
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
  if (auth.user && !reset && !recovery) return <Navigate to={destination} replace />;
  return (
    <main className={`auth-page auth-two-panel${signup ? " auth-signup" : ""}`}>
      <img
        className="auth-scene-photo"
        src="/images/medtek-building.jpg"
        alt=""
        aria-hidden="true"
        width="1204"
        height="904"
        fetchPriority="high"
      />
      <AuthWaves className="auth-scene-waves" />
      <section className="auth-form-panel" aria-label="Account access">
        <div className="auth-brand-header">
          <div className="auth-logo-frame">
            <img
              className="auth-map-logo"
              src="/images/medtek-logo-official.png"
              alt="MedTek"
              width="745"
              height="362"
            />
          </div>
          <div className="auth-system-label">Decision Support System</div>
          <div className="auth-capabilities">
            <span>
              <ChartNoAxesCombined
                size={19}
                strokeWidth={1.5}
                aria-hidden="true"
              />
              Demand forecasting
            </span>
            <span>
              <Network size={19} strokeWidth={1.5} aria-hidden="true" />
              Simulation
            </span>
            <span>
              <Layers3 size={24} strokeWidth={1.5} aria-hidden="true" />
              Decision support
            </span>
          </div>
        </div>
        <div className="auth-form-wrap">
          <AuthWaves className="auth-card-waves" />
          <AuthWaves className="auth-card-waves-top" />
          <header className="auth-product-brand">
            <img
              className="auth-logo auth-mobile-logo"
              src="/images/medtek-logo-official.png"
              alt="MedTek"
              width="745"
              height="362"
            />
            <div className="auth-product-name">MedTek DSS</div>
            <p>Demand forecasting and distribution planning.</p>
          </header>
          {signup || success ? (
            <div className="auth-success" role="status">
              {signup ? <Mail size={28} /> : <CheckCircle2 size={28} />}
              <h1>{signup ? "Access by invitation" : recovery ? "Check your email" : "Password updated"}</h1>
              <p>
                {signup
                  ? "Contact your MedTek administrator and provide the email address you want to use. Your administrator will send an invitation manually. Follow the link in the invitation email to set up your account, then return here to sign in."
                  : recovery
                    ? "If this address belongs to an invited MedTek user, a password recovery email will be sent. Follow its link to choose a new password."
                    : "Your password has been updated. Sign in with the new password."}
              </p>
              <Link
                className="primary full"
                to="/login"
                state={{ from: destination }}
              >
                {recovery ? "Back to sign in" : "Go to sign in"} <ArrowRight size={16} />
              </Link>
            </div>
          ) : (
            <div className="auth-card">
              <h1>{signup ? "Request an invitation" : recovery ? "Reset your password" : reset ? "Choose a new password" : "Sign in"}</h1>
              {signup && (
                <p className="auth-form-description">
                  MedTek access is invite-only. Enter your name and email to continue.
                </p>
              )}
              {signup && previewAuth && (
                <p className="auth-subtitle">
                  Preview only. No account is created.
                </p>
              )}
              {(recovery || reset) && <p className="auth-form-description">{recovery ? "Enter your invited account email address. We’ll send a recovery link if the account is eligible." : "Choose a new password for your MedTek account."}</p>}
              <form
                onSubmit={submit}
                aria-label={signup ? "Sign up" : recovery ? "Password recovery" : reset ? "Choose a new password" : "Sign in"}
                aria-busy={busy || auth.loading}
              >
                {signup && (
                  <label>
                    Full name
                    <input
                      name="name"
                      placeholder="Enter your full name"
                      autoComplete="name"
                      required
                      maxLength={120}
                      value={name}
                      disabled={busy}
                      onChange={(e) => setName(e.target.value)}
                    />
                  </label>
                )}
                {!reset && <label>
                  {previewAuth ? "Email or username" : "Email address"}
                  <div className="auth-field-input">
                    <Mail
                      className="auth-input-icon"
                      size={17}
                      aria-hidden="true"
                    />
                    <input
                      name="email"
                      placeholder={previewAuth ? "Enter your email or username" : "Enter your email address"}
                      type={previewAuth ? "text" : "email"}
                      autoComplete={previewAuth ? "off" : "email"}
                      required
                      value={email}
                      disabled={busy}
                      onChange={(e) => setEmail(e.target.value)}
                    />
                  </div>
                </label>}
                {!signup && !recovery && <div className="auth-password-field">
                  <label htmlFor="password">{reset ? "New password" : "Password"}</label>
                  <div className="password-input">
                    <LockKeyhole
                      className="auth-input-icon"
                      size={17}
                      aria-hidden="true"
                    />
                    <input
                      id="password"
                      name="password"
                      placeholder="Enter your password"
                      type={visible ? "text" : "password"}
                      autoComplete={previewAuth ? "off" : reset ? "new-password" : "current-password"}
                      required
                      value={password}
                      disabled={busy}
                      onChange={(e) => setPassword(e.target.value)}
                      aria-describedby={undefined}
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
                </div>}
                {reset && <label>
                  Confirm new password
                  <input name="confirm-password" type="password" autoComplete="new-password" required value={confirmPassword} disabled={busy} onChange={(e) => setConfirmPassword(e.target.value)} />
                </label>}
                {!signup && !recovery && !reset && <p className="auth-switch"><Link to="/forgot-password">Forgot password?</Link></p>}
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
                      {signup ? "Checking invitation…" : recovery ? "Sending recovery email…" : reset ? "Updating password…" : "Signing in…"}
                    </>
                  ) : auth.loading ? (
                    "Checking session…"
                  ) : (
                    <>
                      {signup
                        ? previewAuth
                          ? "Enter workspace"
                          : "Continue"
                        : recovery
                          ? "Send recovery link"
                          : reset
                            ? "Update password"
                        : "Sign in"}
                      <ArrowRight size={16} />
                    </>
                  )}
                </button>
              </form>
              {!recovery && !reset && <p className="auth-switch">
                <Link
                  to={signup ? "/login" : "/signup"}
                  state={{ from: destination }}
                >
                  {signup ? "Back to sign in" : "Need an invitation?"}
                </Link>
              </p>}
              {recovery && <p className="auth-switch"><Link to="/login">Back to sign in</Link></p>}
              {reset && <p className="auth-switch"><Link to="/login">Cancel password reset</Link></p>}
            </div>
          )}
        </div>
      </section>
    </main>
  );
}
