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
}

export interface AuthContextType {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  login: (username: string, password: string) => Promise<void>;
  loginFromGoogle: (accessToken: string, refreshToken: string) => Promise<void>;
  logout: () => void;
}

export const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function useAuth(): AuthContextType {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
