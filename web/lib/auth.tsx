"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { ApiError, LOGOUT_EVENT, api, getTokens, setTokens } from "./api";
import type { LoginResponse, User } from "./types";

interface AuthState {
  /** undefined = still checking the saved session, null = logged out */
  user: User | null | undefined;
  login: (username: string, password: string) => Promise<User>;
  logout: () => void;
  setUser: (user: User) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null | undefined>(undefined);

  // On first load: if tokens are saved, ask the API who we are.
  useEffect(() => {
    let cancelled = false;
    const restore = async () => {
      if (!getTokens()) return null;
      try {
        return await api<User>("/auth/me/");
      } catch {
        return null;
      }
    };
    restore().then((restored) => !cancelled && setUser(restored));
    const onForcedLogout = () => setUser(null);
    window.addEventListener(LOGOUT_EVENT, onForcedLogout);
    return () => {
      cancelled = true;
      window.removeEventListener(LOGOUT_EVENT, onForcedLogout);
    };
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const data = await api<LoginResponse>("/auth/login/", {
      method: "POST",
      body: { username, password },
      auth: false,
    });
    if (data.user.role === "agent") {
      // The web portal is for buyers and administrators only.
      throw new ApiError(403, "wrong_app", "Field agents use the Agri-Tech mobile app, not this portal.");
    }
    setTokens({ access: data.access, refresh: data.refresh });
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(() => {
    setTokens(null);
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, login, logout, setUser }), [user, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}

export function homeFor(user: User): string {
  return user.role === "admin" ? "/admin" : "/dashboard";
}
