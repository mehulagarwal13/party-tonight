// Tokens live in localStorage (works in browsers and inside Capacitor). Every access is guarded:
// storage can be missing or blocked, and the app must still render signed out.
const KEY = "pp.tokens";

export type Tokens = { access_token: string; refresh_token: string };

export function getTokens(): Tokens | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Tokens) : null;
  } catch {
    return null;
  }
}

// Another tab signing in or out must be seen here too.
if (typeof window !== "undefined") {
  window.addEventListener("storage", (e) => {
    if (e.key === KEY) window.dispatchEvent(new Event("auth:change"));
  });
}

export function setTokens(tokens: Tokens | null): void {
  try {
    if (tokens) {
      const { access_token, refresh_token } = tokens;
      localStorage.setItem(KEY, JSON.stringify({ access_token, refresh_token }));
    } else {
      localStorage.removeItem(KEY);
    }
  } catch {
    /* storage unavailable: the session just will not survive a reload */
  }
  window.dispatchEvent(new Event("auth:change"));
}
