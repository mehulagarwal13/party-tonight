import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useRef, useSyncExternalStore, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { Skeleton } from "../components/ui/Skeleton";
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

// The last known profile is kept on the device so a ticket still opens with no signal at the door.
const ME_KEY = "pp.me";
function readMe(): Me | undefined {
  try {
    const raw = localStorage.getItem(ME_KEY);
    return raw ? (JSON.parse(raw) as Me) : undefined;
  } catch {
    return undefined;
  }
}
function writeMe(me: Me | null): void {
  try {
    if (me) localStorage.setItem(ME_KEY, JSON.stringify(me));
    else localStorage.removeItem(ME_KEY);
  } catch {
    /* storage unavailable: the app still works online */
  }
}

function subscribe(cb: () => void) {
  window.addEventListener("auth:change", cb);
  return () => window.removeEventListener("auth:change", cb);
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const signedIn = useSyncExternalStore(subscribe, () => !!getTokens(), () => false);
  const me = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      const fresh = await api<Me>("/me");
      writeMe(fresh);
      return fresh;
    },
    enabled: signedIn,
    retry: false,
    placeholderData: () => (getTokens() ? readMe() : undefined),
  });

  // However a signed-in session ends (logout, expired, signed out in another tab), nothing of the
  // previous person stays behind: cached screens, the saved profile and the offline ticket cache.
  // Only on that change: clearing on first load would wipe queries a signed-out visitor just started.
  const wasSignedIn = useRef(signedIn);
  useEffect(() => {
    if (wasSignedIn.current && !signedIn) {
      qc.clear();
      writeMe(null);
      if (typeof caches !== "undefined") void caches.delete("tickets");
    }
    wasSignedIn.current = signedIn;
  }, [signedIn, qc]);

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
      if (tokens) await stopPush();
      if (tokens) await api("/auth/logout", { method: "POST", body: JSON.stringify({ refresh_token: tokens.refresh_token }) }).catch(() => {});
      setTokens(null);
    },
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** This device's alerts belong to the person signing out: drop them on the server and in the
 * browser, or the next person on this phone would see the last one's messages on the lock screen. */
async function stopPush(): Promise<void> {
  try {
    const sub = await (await navigator.serviceWorker?.getRegistration())?.pushManager?.getSubscription();
    if (!sub) return;
    await api("/me/push/unsubscribe", { method: "POST", body: JSON.stringify({ endpoint: sub.endpoint }) }).catch(() => {});
    await sub.unsubscribe();
  } catch {
    // no service worker or push support here: nothing to stop
  }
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
  if (loading) return <Skeleton className="mt-6 h-48" />;
  const here = location.pathname + location.search + location.hash;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(here)}`} replace />;
  return <>{children}</>;
}
