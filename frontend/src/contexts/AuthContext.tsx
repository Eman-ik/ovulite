import { useEffect, useRef, useState, useCallback, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { getRoleLandingPath } from "@/lib/roleRoutes";
import { AuthContext, type User } from "./auth";

export type { AuthContextType, User } from "./auth";

const TOKEN_KEY = "ovulite_token";
const REFRESH_TOKEN_KEY = "ovulite_refresh_token";
const TOKEN_REFRESH_INTERVAL = 25 * 60 * 1000; // 25 minutes (5 min before 30 min expiry)

/** After an administrator's reset the account must set a new password before anything else (SRS FR1.10). */
const firstPage = (u: User) => (u.must_change_password ? "/change-password" : getRoleLandingPath(u.role));

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const [refreshToken, setRefreshToken] = useState<string | null>(() => localStorage.getItem(REFRESH_TOKEN_KEY));
  // Only a stored token needs checking at start-up; without one there is nothing to wait for.
  const [isLoading, setIsLoading] = useState(() => localStorage.getItem(TOKEN_KEY) !== null);
  const startupToken = useRef(token);
  const navigate = useNavigate();

  const loadUser = useCallback(async (accessToken: string) => {
    try {
      // Add 5 second timeout for loading user
      const loadUserPromise = api.get<User>("/auth/me", {
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      
      const timeoutPromise = new Promise((_, reject) =>
        setTimeout(() => reject(new Error("User load timeout")), 5000)
      );
      
      const res = await Promise.race([loadUserPromise, timeoutPromise]) as Awaited<typeof loadUserPromise>;
      setUser(res.data);
    } catch (error) {
      console.error("[AuthContext] Failed to load user:", error);
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(REFRESH_TOKEN_KEY);
      setToken(null);
      setRefreshToken(null);
      setUser(null);
    }
  }, []);

  // The server spends a refresh token when it is used and returns a new one, so two refreshes must never send the
  // same token: calls made while one is in flight share its result. Another tab may also have refreshed first with
  // the token stored here; then its new pair is adopted instead of signing out.
  const refreshInFlight = useRef<Promise<boolean> | null>(null);

  const refreshAccessToken = useCallback(() => {
    refreshInFlight.current ??= (async () => {
      const storedRefreshToken = localStorage.getItem(REFRESH_TOKEN_KEY);
      if (!storedRefreshToken) {
        console.log("[AuthContext] No refresh token available");
        return false;
      }

      try {
        console.log("[AuthContext] Refreshing access token...");
        const res = await api.post<{ access_token: string; refresh_token: string; token_type: string }>(
          "/auth/refresh",
          { refresh_token: storedRefreshToken },
        );

        const { access_token: newAccessToken, refresh_token: newRefreshToken } = res.data;
        localStorage.setItem(TOKEN_KEY, newAccessToken);
        localStorage.setItem(REFRESH_TOKEN_KEY, newRefreshToken);
        setToken(newAccessToken);
        setRefreshToken(newRefreshToken);
        console.log("[AuthContext] Token refreshed successfully");
        return true;
      } catch (error) {
        const current = localStorage.getItem(REFRESH_TOKEN_KEY);
        if (current && current !== storedRefreshToken) {
          setToken(localStorage.getItem(TOKEN_KEY));
          setRefreshToken(current);
          return true;
        }
        console.error("[AuthContext] Token refresh failed:", error);
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(REFRESH_TOKEN_KEY);
        setToken(null);
        setRefreshToken(null);
        setUser(null);
        return false;
      }
    })().finally(() => {
      refreshInFlight.current = null;
    });
    return refreshInFlight.current;
  }, []);

  useEffect(() => {
    if (!token || !refreshToken) return;

    console.log("[AuthContext] Setting up automatic token refresh (every 25 min)");
    const interval = setInterval(() => {
      refreshAccessToken();
    }, TOKEN_REFRESH_INTERVAL);

    return () => clearInterval(interval);
  }, [token, refreshToken, refreshAccessToken]);

  // Restore the session once, for the token stored at start-up. loadUser is stable, so this runs once.
  useEffect(() => {
    if (startupToken.current) loadUser(startupToken.current).finally(() => setIsLoading(false));
  }, [loadUser]);

  useEffect(() => {
    const onUnauthorized = async () => {
      console.log("[AuthContext] Received 401 - attempting token refresh");
      const refreshed = await refreshAccessToken();
      if (!refreshed) {
        navigate("/login");
      }
    };

    window.addEventListener("ovulite:unauthorized", onUnauthorized);
    return () => {
      window.removeEventListener("ovulite:unauthorized", onUnauthorized);
    };
  }, [navigate, refreshAccessToken]);

  const login = useCallback(
    async (username: string, password: string) => {
      const params = new URLSearchParams();
      params.append("username", username);
      params.append("password", password);

      console.log("[AuthContext] Attempting login for user:", username);
      try {
        const res = await api.post<{ access_token: string; refresh_token: string; token_type: string }>(
          "/auth/login",
          params,
          { headers: { "Content-Type": "application/x-www-form-urlencoded" } },
        );

        console.log("[AuthContext] Login successful, got tokens");
        const accessToken = res.data.access_token;
        const refreshTokenValue = res.data.refresh_token;
        localStorage.setItem(TOKEN_KEY, accessToken);
        localStorage.setItem(REFRESH_TOKEN_KEY, refreshTokenValue);
        setToken(accessToken);
        setRefreshToken(refreshTokenValue);

        console.log("[AuthContext] Fetching user profile with token...");
        const userRes = await api.get<User>("/auth/me", {
          headers: { Authorization: `Bearer ${accessToken}` },
        });
        console.log("[AuthContext] Got user profile:", userRes.data.username);
        setUser(userRes.data);

        navigate(firstPage(userRes.data));
      } catch (error) {
        console.error("[AuthContext] Login failed:", error);
        throw error;
      }
    },
    [navigate],
  );

  const loginFromGoogle = useCallback(
    async (accessToken: string, refreshTokenValue: string) => {
      localStorage.setItem(TOKEN_KEY, accessToken);
      localStorage.setItem(REFRESH_TOKEN_KEY, refreshTokenValue);
      setToken(accessToken);
      setRefreshToken(refreshTokenValue);

      const userRes = await api.get<User>("/auth/me", {
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      setUser(userRes.data);
      navigate(firstPage(userRes.data));
    },
    [navigate],
  );

  const changePassword = useCallback(
    async (currentPassword: string, newPassword: string) => {
      const res = await api.post<{ access_token: string; refresh_token: string }>("/auth/change-password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      // The old session is over; keep the fresh one the server returned.
      localStorage.setItem(TOKEN_KEY, res.data.access_token);
      localStorage.setItem(REFRESH_TOKEN_KEY, res.data.refresh_token);
      setToken(res.data.access_token);
      setRefreshToken(res.data.refresh_token);
      const userRes = await api.get<User>("/auth/me", {
        headers: { Authorization: `Bearer ${res.data.access_token}` },
      });
      setUser(userRes.data);
      navigate(getRoleLandingPath(userRes.data.role));
    },
    [navigate],
  );



  const logout = useCallback(() => {
    const currentToken = localStorage.getItem(TOKEN_KEY);
    if (currentToken) {
      // Best-effort: revoke the token server-side so it can't be reused if
      // leaked, but don't block clearing local state if the request fails
      // (e.g. offline logout).
      api
        .post("/auth/logout", null, { headers: { Authorization: `Bearer ${currentToken}` } })
        .catch((error) => console.error("[AuthContext] Server-side logout failed:", error));
    }
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    setToken(null);
    setRefreshToken(null);
    setUser(null);
    navigate("/login");
  }, [navigate]);

  return (
    <AuthContext.Provider value={{ user, token, isLoading, login, loginFromGoogle, logout, changePassword }}>
      {children}
    </AuthContext.Provider>
  );
}
