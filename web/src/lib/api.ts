import { getTokens, setTokens, type Tokens } from "./auth";

// Empty VITE_API_URL means same origin; set it for Capacitor builds and local dev.
const BASE = `${import.meta.env.VITE_API_URL ?? ""}/api/v1`;

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public requestId?: string,
    public fields?: Record<string, string>,
  ) {
    super(message);
  }
}

// One refresh at a time: when several requests expire together they share a single refresh,
// because the server treats a reused refresh token as theft and ends the session.
let refreshing: Promise<boolean> | null = null;

function refreshTokens(): Promise<boolean> {
  refreshing ??= (async () => {
    const tokens = getTokens();
    if (!tokens) return false;
    try {
      const res = await fetch(`${BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: tokens.refresh_token }),
      });
      if (!res.ok) {
        setTokens(null); // refresh token is dead: signed out
        return false;
      }
      setTokens((await res.json()) as Tokens);
      return true;
    } catch {
      return false; // offline: keep the tokens and try again later
    }
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers);
  const isForm = init.body instanceof FormData; // the browser sets the multipart boundary
  if (init.body && !isForm && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const tokens = getTokens();
  if (tokens) headers.set("Authorization", `Bearer ${tokens.access_token}`);
  return fetch(`${BASE}${path}`, { ...init, headers });
}

/** Calls the API with the user's token, refreshing it once if it expired. */
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res = await send(path, init);
  if (res.status === 401 && getTokens()) {
    const body = await res.clone().json().catch(() => ({}));
    if (["token_expired", "invalid_token"].includes(body.code) && (await refreshTokens())) {
      res = await send(path, init);
    }
  }
  if (!res.ok) {
    const b = await res.json().catch(() => ({}));
    throw new ApiError(res.status, b.code ?? "http_error", b.message ?? res.statusText, b.request_id, b.fields);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

/** Fetches a protected file (an image that needs the sign-in token) as an object URL. */
export async function apiBlobUrl(path: string): Promise<string> {
  let res = await send(path, {});
  if (res.status === 401 && getTokens() && (await refreshTokens())) res = await send(path, {});
  if (!res.ok) {
    const b = await res.json().catch(() => ({}));
    throw new ApiError(res.status, b.code ?? "http_error", b.message ?? res.statusText, b.request_id);
  }
  return URL.createObjectURL(await res.blob());
}
