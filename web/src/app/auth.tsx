import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useSyncExternalStore, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { getTokens, setTokens } from "../lib/auth";
import type { Me, TokenOut } from "../lib/types";

type Register = { email: string; password: string; username: string; full_name: string; dob: string };
type AuthValue = {
  user: Me | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (data: Register) => Promise<void>;
  logout: () => Promise<void>;
};

const Ctx = createContext<AuthValue | null>(null);

function subscribe(cb: () => void) {
  window.addEventListener("auth:change", cb);
  return () => window.removeEventListener("auth:change", cb);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const signedIn = useSyncExternalStore(subscribe, () => !!getTokens(), () => false);
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/me"), enabled: signedIn, retry: false });

  const start = async (path: string, body: object) => {
    setTokens(await api<TokenOut>(path, { method: "POST", body: JSON.stringify(body) }));
    await qc.invalidateQueries({ queryKey: ["me"] });
  };

  const value: AuthValue = {
    user: signedIn ? (me.data ?? null) : null,
    loading: signedIn && me.isPending,
    login: (email, password) => start("/auth/login", { email, password }),
    register: (data) => start("/auth/register", data),
    logout: async () => {
      const tokens = getTokens();
      if (tokens) await api("/auth/logout", { method: "POST", body: JSON.stringify({ refresh_token: tokens.refresh_token }) }).catch(() => {});
      setTokens(null);
      qc.clear();
    },
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useAuth must be used inside AuthProvider");
  return v;
}

/** Wrap a screen that needs a signed-in user; sends everyone else to /login and back. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return null;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />;
  return <>{children}</>;
}
