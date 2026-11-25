import { createContext, useContext } from "react";

/**
 * The auth context and its hook. AuthProvider (AuthContext.tsx) fills it; this module holds no component, so React
 * Fast Refresh can reload the provider file on its own.
 */

export interface User {
  user_id: number;
  organization_id: number | null;
  username: string;
  role: string | null;
  full_name: string | null;
  email: string | null;
  active: boolean;
  created_at: string;
  /** True after an administrator's reset, until the user sets a new password (SRS FR1.10). */
  must_change_password?: boolean;
  /** SRS FR2.26 (migration 046): may import files. */
  data_manager?: boolean;
  /** SRS FR1.26: the role an administrator is viewing as, read-only. */
  viewing_as?: string | null;
}

export interface AuthContextType {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  login: (username: string, password: string) => Promise<void>;
  /** Begin a session from the server's answer to a Google sign-in; its refresh token is already in the cookie. */
  loginFromGoogle: (answer: { access_token: string; idle_timeout_minutes?: number }) => Promise<void>;
  logout: () => void;
  /** Set a new password (SRS FR1.21); other sessions end, and this one continues with fresh tokens. */
  changePassword: (currentPassword: string, newPassword: string) => Promise<void>;
}

export const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function useAuth(): AuthContextType {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
