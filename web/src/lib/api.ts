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
    // Two tabs expiring together must not both spend the same refresh token (the server reads a
    // second use as theft), so the refresh takes a cross-tab lock and re-reads the tokens inside it.
    const lock = typeof navigator !== "undefined" ? navigator.locks : undefined;
    return lock ? lock.request("pp-refresh", doRefresh) : doRefresh();
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

async function doRefresh(): Promise<boolean> {
  const tokens = getTokens(); // read inside the lock: another tab may just have refreshed
  if (!tokens) return false;
  try {
    const res = await fetch(`${BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: tokens.refresh_token }),
    });
    if (!res.ok) {
      if ([400, 401, 403].includes(res.status)) setTokens(null); // the token is dead: signed out
      return false; // a server hiccup (5xx, 429) must not sign anyone out
    }
    setTokens((await res.json()) as Tokens);
    return true;
  } catch {
    return false; // offline: keep the tokens and try again later
  }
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

type ConsentHandler = (kind: string, partyId: string | null) => Promise<boolean>;
let askConsent: ConsentHandler | null = null;
/** The consent feature registers the signing sheet here: it resolves true once the person signed. */
export function setConsentHandler(fn: ConsentHandler | null): void {
  askConsent = fn;
}

/** Calls the API with the user's token, refreshing it once if it expired. When the server needs a
 * signed agreement first (409 consent_required) the signing sheet opens and the call is repeated. */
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
    if (b.code === "consent_required" && b.fields?.kind && askConsent && (await askConsent(b.fields.kind, b.fields.party_id || null))) {
      return api<T>(path, init);
    }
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
