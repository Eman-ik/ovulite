import { useEffect, useRef, useState, useCallback, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import api, { setAccessToken } from "@/lib/api";
import { getRoleLandingPath } from "@/lib/roleRoutes";
import { AuthContext, type User } from "./auth";
import { IdleWarning } from "@/components/IdleWarning";
import { forgetResults } from "@/lib/keptResult";
import { clearAllDrafts } from "@/lib/unsavedWorkStore";
import { setViewAsRole } from "@/lib/viewAs";
import { ViewAsBanner } from "@/components/ViewAsBanner";

export type { AuthContextType, User } from "./auth";

/**
 * Sessions (PLAN step 2.5; SRS FR1.7, SEC-16).
 *
 * - The access token is kept in memory (lib/api.ts); the refresh token is an HttpOnly cookie the page cannot read. A
 *   reload asks /auth/refresh for a new access token through the cookie.
 * - The session ends after the server's idle period (30 minutes by default) without mouse, keyboard or touch
 *   activity, in any open tab. A warning comes first, with a button to stay signed in. The tokens are renewed only
 *   while the user is active, at most every RENEW_EVERY_MS, so the server refuses an inactive session too.
 * - Renewals are queued across tabs (navigator.locks): each one spends the refresh token it sends.
 * - Nothing about sign-in is written to the browser console (security review P9).
 */

interface TokenAnswer {
  access_token: string;
  idle_timeout_minutes?: number;
}

const RENEW_EVERY_MS = 5 * 60 * 1000; // the server's IDLE_RENEWAL_MINUTES
const ACTIVITY_KEY = "ovulite_last_activity"; // a time, shared by the tabs; never a credential
const LEGACY_KEYS = ["ovulite_token", "ovulite_refresh_token"]; // where tokens were kept before step 2.5
const CHANNEL = "ovulite-auth";
// Whether this browser has a session to restore. Not a credential: it only saves a pointless renewal (and a refused
// request) on every page a visitor who is not signed in opens.
const HINT_KEY = "ovulite_signed_in";

function setHint(on: boolean): void {
  try {
    if (on) localStorage.setItem(HINT_KEY, "1");
    else localStorage.removeItem(HINT_KEY);
  } catch {
    /* storage blocked: the cookie is tried on every load instead */
  }
}

function hasHint(): boolean {
  try {
    return localStorage.getItem(HINT_KEY) === "1";
  } catch {
    return true;
  }
}

/** After an administrator's reset the account must set a new password before anything else (SRS FR1.10). */
const firstPage = (u: User) => (u.must_change_password ? "/change-password" : getRoleLandingPath(u.role));

function readSharedActivity(): number {
  try {
    return Number(localStorage.getItem(ACTIVITY_KEY)) || 0;
  } catch {
    return 0;
  }
}

function writeSharedActivity(at: number): void {
  try {
    localStorage.setItem(ACTIVITY_KEY, String(at));
  } catch {
    /* storage blocked: this tab still tracks its own activity */
  }
}

/** Run `task` while holding the cross-tab renewal lock, where the browser has one. */
async function withRenewalLock<T>(task: () => Promise<T>): Promise<T> {
  const locks = (navigator as Navigator & { locks?: LockManager }).locks;
  return locks ? locks.request("ovulite-refresh", task) : task();
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  // Until the cookie has been tried, nobody is known to be signed in or out.
  const [isLoading, setIsLoading] = useState(true);
  const [idleMinutes, setIdleMinutes] = useState(30);
  const [warningSeconds, setWarningSeconds] = useState<number | null>(null);
  const navigate = useNavigate();

  const lastActivity = useRef(Date.now());
  const lastRenewal = useRef(0);
  const channel = useRef<BroadcastChannel | null>(null);

  const adopt = useCallback((answer: TokenAnswer) => {
    setAccessToken(answer.access_token);
    setToken(answer.access_token);
    if (answer.idle_timeout_minutes) setIdleMinutes(answer.idle_timeout_minutes);
    lastRenewal.current = Date.now();
    setHint(true);
  }, []);

  const clearSession = useCallback(() => {
    setViewAsRole(null);  // the view ends with the session (FR1.26)
    setAccessToken(null);
    setToken(null);
    setUser(null);
    setWarningSeconds(null);
    setHint(false);
  }, []);

  // One renewal at a time in this tab; calls made meanwhile share its result.
  const refreshInFlight = useRef<Promise<boolean> | null>(null);
  const refreshAccessToken = useCallback(() => {
    refreshInFlight.current ??= withRenewalLock(async () => {
      try {
        const res = await api.post<TokenAnswer>("/auth/refresh");
        adopt(res.data);
        return true;
      } catch {
        setHint(false);
        return false;
      }
    }).finally(() => {
      refreshInFlight.current = null;
    });
    return refreshInFlight.current;
  }, [adopt]);

  const loadUser = useCallback(async () => {
    const res = await api.get<User>("/auth/me");
    setUser(res.data);
    return res.data;
  }, []);

  // Start-up: tokens left in localStorage by an older version are deleted, unused; then the cookie is tried.
  useEffect(() => {
    try {
      LEGACY_KEYS.forEach((key) => localStorage.removeItem(key));
    } catch {
      /* nothing stored */
    }
    let cancelled = false;
    (async () => {
      if (hasHint() && (await refreshAccessToken())) {
        try {
          if (!cancelled) await loadUser();
        } catch {
          if (!cancelled) clearSession();
        }
      }
      if (!cancelled) setIsLoading(false);
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshAccessToken, loadUser, clearSession]);

  const endSession = useCallback(
    (reason?: "idle") => {
      // The access token names the session; if it has expired, the cookie does (with the app header).
      api.post("/auth/logout").catch(() => undefined);
      // Drafts of unsaved forms hold clinical values (SRS USE-12): signing out removes them. An idle sign-out keeps
      // them for the same person, who is offered them on signing in again.
      forgetResults();
      if (reason !== "idle") clearAllDrafts();
      clearSession();
      channel.current?.postMessage({ type: "signed-out", reason });
      navigate(reason === "idle" ? "/login?signedOut=idle" : "/login");
    },
    [clearSession, navigate],
  );

  // Other tabs: a sign-out in one ends the session in all of them.
  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const bc = new BroadcastChannel(CHANNEL);
    channel.current = bc;
    bc.onmessage = (event) => {
      if (event.data?.type === "signed-out") {
        clearSession();
        navigate(event.data.reason === "idle" ? "/login?signedOut=idle" : "/login");
      }
    };
    return () => {
      bc.close();
      channel.current = null;
    };
  }, [clearSession, navigate]);

  // Activity: mouse, keyboard, touch and scrolling, in this tab or another. While the warning shows, only its button
  // keeps the session (a mouse passing over the screen is not someone at the desk).
  const warningShown = warningSeconds !== null;
  useEffect(() => {
    if (!user) return;
    let lastWrite = 0;
    const onActivity = () => {
      if (warningShown) return;
      const now = Date.now();
      lastActivity.current = now;
      if (now - lastWrite > 15_000) {
        lastWrite = now;
        writeSharedActivity(now);
      }
    };
    const events = ["pointerdown", "pointermove", "keydown", "wheel", "touchstart", "scroll"] as const;
    events.forEach((name) => window.addEventListener(name, onActivity, { passive: true }));
    return () => events.forEach((name) => window.removeEventListener(name, onActivity));
  }, [user, warningShown]);

  // Once a second: the warning, the idle sign-out, and renewal while active.
  useEffect(() => {
    if (!user) return;
    const idleMs = idleMinutes * 60_000;
    const warnMs = Math.min(2 * 60_000, idleMs / 2);
    const tick = window.setInterval(() => {
      const now = Date.now();
      const active = Math.max(lastActivity.current, readSharedActivity());
      const idle = now - active;
      if (idle >= idleMs) {
        window.clearInterval(tick);
        endSession("idle");
        return;
      }
      setWarningSeconds(idle >= idleMs - warnMs ? Math.ceil((idleMs - idle) / 1000) : null);
      if (active > lastRenewal.current && now - lastRenewal.current >= RENEW_EVERY_MS && idle < idleMs - warnMs) {
        void refreshAccessToken();
      }
    }, 1000);
    return () => window.clearInterval(tick);
  }, [user, idleMinutes, endSession, refreshAccessToken]);

  const staySignedIn = useCallback(async () => {
    const now = Date.now();
    lastActivity.current = now;
    writeSharedActivity(now);
    setWarningSeconds(null);
    if (!(await refreshAccessToken())) endSession("idle");
  }, [refreshAccessToken, endSession]);

  // A request refused with 401: try renewing through the cookie once; otherwise sign in again.
  useEffect(() => {
    const onUnauthorized = async () => {
      if (!(await refreshAccessToken())) {
        clearSession();
        navigate("/login");
      }
    };
    window.addEventListener("ovulite:unauthorized", onUnauthorized);
    return () => window.removeEventListener("ovulite:unauthorized", onUnauthorized);
  }, [navigate, refreshAccessToken, clearSession]);

  const begin = useCallback(
    async (answer: TokenAnswer) => {
      setViewAsRole(null);
      adopt(answer);
      const now = Date.now();
      lastActivity.current = now;
      writeSharedActivity(now);
      const me = await loadUser();
      navigate(firstPage(me));
    },
    [adopt, loadUser, navigate],
  );

  const login = useCallback(
    async (username: string, password: string) => {
      const params = new URLSearchParams();
      params.append("username", username);
      params.append("password", password);
      const res = await api.post<TokenAnswer>("/auth/login", params, {
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
      });
      await begin(res.data);
    },
    [begin],
  );

  const loginFromGoogle = useCallback(async (answer: TokenAnswer) => begin(answer), [begin]);

  const changePassword = useCallback(
    async (currentPassword: string, newPassword: string) => {
      const res = await api.post<TokenAnswer>("/auth/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      // The old session is over; keep the fresh one the server returned (its refresh token is in the new cookie).
      adopt(res.data);
      const me = await loadUser();
      navigate(getRoleLandingPath(me.role));
    },
    [adopt, loadUser, navigate],
  );

  const logout = useCallback(() => endSession(), [endSession]);

  return (
    <AuthContext.Provider value={{ user, token, isLoading, login, loginFromGoogle, logout, changePassword }}>
      <ViewAsBanner />
      {children}
      {user && warningSeconds !== null && (
        <IdleWarning secondsLeft={warningSeconds} idleMinutes={idleMinutes} onStay={staySignedIn} onSignOut={logout} />
      )}
    </AuthContext.Provider>
  );
}
