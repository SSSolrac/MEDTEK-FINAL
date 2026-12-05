import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { ApiError, request, SESSION_EXPIRED } from "./http";
import { clearSimulationResponseCache } from "./api";
import { clearRevisedHistoricalScenarioCache } from "./revisedHistory";
import { previewAuth } from "./config";
import type { User } from "../types";

function readUser(response: unknown): User | null {
  if (!response || typeof response !== "object" || !("user" in response))
    throw new Error("Invalid sign-in response. Please try again.");
  if (response.user === null) return null;
  const user = response.user;
  if (
    !user ||
    typeof user !== "object" ||
    !("id" in user) ||
    typeof user.id !== "string" ||
    !user.id ||
    !("name" in user) ||
    typeof user.name !== "string" ||
    !user.name ||
    !("email" in user) ||
    typeof user.email !== "string" ||
    !user.email
  )
    throw new Error("Invalid sign-in response. Please try again.");
  return { id: user.id, name: user.name, email: user.email };
}
const previewSessionKey = "medtek-preview-session";
const idleTimeoutMs = 15 * 60 * 1000;
let recoveryAccessToken: string | null = null;
export function capturePasswordRecoveryToken(token: string) {
  recoveryAccessToken = token;
}
export function clearPasswordRecoveryToken() {
  recoveryAccessToken = null;
}
const previewUser: User = {
  id: "preview-session",
  name: "Preview access",
  email: "",
};
function rememberPreview(enabled: boolean) {
  try {
    if (enabled) sessionStorage.setItem(previewSessionKey, "active");
    else sessionStorage.removeItem(previewSessionKey);
  } catch {
    /* In-memory access still works if browser storage is disabled. */
  }
}
function useSession() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const revision = useRef(0);
  useEffect(() => {
    if (previewAuth) {
      try {
        if (sessionStorage.getItem(previewSessionKey) === "active")
          setUser(previewUser);
      } catch {
        /* Storage is optional. */
      }
      setLoading(false);
      return;
    }
    let active = true;
    const version = ++revision.current;
    request<{ user: User | null }>("/auth/me", undefined, true)
      .then((response) => {
        if (active && revision.current === version) setUser(readUser(response));
      })
      .catch((e) => {
        if (
          active &&
          revision.current === version &&
          !(e instanceof ApiError && e.status === 401)
        )
          setError(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    const expired = () => {
      clearSimulationResponseCache();
      clearRevisedHistoricalScenarioCache();
      revision.current++;
      setUser(null);
      setError("Your session has expired. Please sign in again.");
    };
    window.addEventListener(SESSION_EXPIRED, expired);
    return () => {
      active = false;
      window.removeEventListener(SESSION_EXPIRED, expired);
    };
  }, []);
  const login = useCallback(async (email: string, password: string) => {
    clearSimulationResponseCache();
    clearRevisedHistoricalScenarioCache();
    if (previewAuth) {
      rememberPreview(true);
      setUser(previewUser);
      setError("");
      return;
    }
    revision.current++;
    const response = await request<{ user: User }>(
      "/auth/login",
      { email, password },
      true,
    );
    const nextUser = readUser(response);
    if (!nextUser)
      throw new Error("Sign-in was not completed. Please try again.");
    setUser(nextUser);
    setError("");
  }, []);
  const signup = useCallback(
    async (name: string, email: string) => {
      if (previewAuth) {
        rememberPreview(true);
        setUser(previewUser);
        setError("");
        return;
      }
      await request("/auth/signup", { name, email }, true);
    },
    [],
  );
  const requestPasswordRecovery = useCallback(async (email: string) => {
    await request("/auth/password-recovery", { email }, true);
  }, []);
  const completePasswordRecovery = useCallback(async (password: string) => {
    if (!recoveryAccessToken)
      throw new Error("The recovery link is missing or expired. Request a new one.");
    const token = recoveryAccessToken;
    await request("/auth/password-reset", { access_token: token, password }, true);
    recoveryAccessToken = null;
  }, []);
  const logout = useCallback(async () => {
    if (previewAuth) {
      rememberPreview(false);
      setUser(null);
      setError("");
      return;
    }
    try {
      await request("/auth/logout", {}, true);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) throw e;
    }
    clearSimulationResponseCache();
    clearRevisedHistoricalScenarioCache();
    revision.current++;
    setUser(null);
    setError("");
  }, []);

  useEffect(() => {
    if (!user) return;

    let timer = 0;
    const resetIdleTimer = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        // Start server-side logout, then end the local session immediately.
        void logout().catch(() => undefined);
        clearSimulationResponseCache();
        clearRevisedHistoricalScenarioCache();
        revision.current++;
        setUser(null);
        setError("You were signed out after 15 minutes of inactivity. Please sign in again.");
      }, idleTimeoutMs);
    };

    const activityEvents: Array<keyof WindowEventMap> = [
      "pointerdown",
      "pointermove",
      "keydown",
      "touchstart",
      "scroll",
    ];
    activityEvents.forEach((event) =>
      window.addEventListener(event, resetIdleTimer, { passive: true }),
    );
    resetIdleTimer();

    return () => {
      window.clearTimeout(timer);
      activityEvents.forEach((event) =>
        window.removeEventListener(event, resetIdleTimer),
      );
    };
  }, [user, logout]);

  return { user, loading, error, login, signup, logout, requestPasswordRecovery, completePasswordRecovery };
}
const AuthContext = createContext<ReturnType<typeof useSession> | null>(null);
export function AuthProvider({ children }: { children: ReactNode }) {
  const session = useSession();
  return (
    <AuthContext.Provider value={session}>{children}</AuthContext.Provider>
  );
}
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("AuthProvider required");
  return context;
}
export function RequireAuth() {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading)
    return (
      <div className="session-loading" role="status">
        Checking session…
      </div>
    );
  if (!user)
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: location.pathname + location.search }}
      />
    );
  return <Outlet />;
}
