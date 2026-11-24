// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "./api";
import { getTokens, setTokens } from "./auth";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const expired = () => json({ code: "token_expired", message: "x", request_id: "r" }, 401);

beforeEach(() => setTokens({ access_token: "old", refresh_token: "r1" }));
afterEach(() => {
  vi.unstubAllGlobals();
  setTokens(null);
});

describe("api", () => {
  it("sends the access token and returns JSON", async () => {
    const fetchMock = vi.fn(async () => json({ ok: 1 }));
    vi.stubGlobal("fetch", fetchMock);
    expect(await api("/me")).toEqual({ ok: 1 });
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/v1/me");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer old");
  });

  it("refreshes an expired token once and retries", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
      calls.push(url);
      if (url.endsWith("/auth/refresh")) return json({ access_token: "new", refresh_token: "r2" });
      return new Headers(init.headers).get("Authorization") === "Bearer new" ? json({ ok: 1 }) : expired();
    });
    expect(await api("/me")).toEqual({ ok: 1 });
    expect(calls.filter((u) => u.endsWith("/auth/refresh"))).toHaveLength(1);
    expect(getTokens()).toEqual({ access_token: "new", refresh_token: "r2" });
  });

  it("shares ONE refresh between parallel expired requests", async () => {
    let refreshes = 0;
    vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
      if (url.endsWith("/auth/refresh")) {
        refreshes++;
        await new Promise((r) => setTimeout(r, 10));
        return json({ access_token: "new", refresh_token: "r2" });
      }
      return new Headers(init.headers).get("Authorization") === "Bearer new" ? json({ ok: 1 }) : expired();
    });
    await Promise.all([api("/a"), api("/b"), api("/c")]);
    expect(refreshes).toBe(1);
  });

  it("signs out when the refresh token is rejected", async () => {
    vi.stubGlobal("fetch", async (url: string) =>
      url.endsWith("/auth/refresh") ? json({ code: "invalid_token", message: "x" }, 401) : expired(),
    );
    await expect(api("/me")).rejects.toMatchObject({ status: 401 });
    expect(getTokens()).toBeNull();
  });

  it("keeps the tokens when the refresh fails because we are offline", async () => {
    vi.stubGlobal("fetch", async (url: string) => {
      if (url.endsWith("/auth/refresh")) throw new TypeError("offline");
      return expired();
    });
    await expect(api("/me")).rejects.toBeInstanceOf(ApiError);
    expect(getTokens()).not.toBeNull();
  });

  it("does not try to refresh for wrong-password errors", async () => {
    const fetchMock = vi.fn(async () => json({ code: "invalid_credentials", message: "Wrong email or password." }, 401));
    vi.stubGlobal("fetch", fetchMock);
    await expect(api("/auth/login", { method: "POST", body: "{}" })).rejects.toMatchObject({ code: "invalid_credentials" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("maps the error shape, including field errors", async () => {
    vi.stubGlobal("fetch", async () => json({ code: "validation_error", message: "m", request_id: "r9", fields: { dob: "Must be 18+" } }, 422));
    const err = await api("/x").catch((e) => e);
    expect(err).toMatchObject({ status: 422, code: "validation_error", requestId: "r9", fields: { dob: "Must be 18+" } });
  });

  it("sends FormData without forcing a JSON content type", async () => {
    const fetchMock = vi.fn(async () => json({}));
    vi.stubGlobal("fetch", fetchMock);
    await api("/me/photo", { method: "PUT", body: new FormData() });
    const init = (fetchMock.mock.calls[0] as unknown as [string, RequestInit])[1];
    expect(new Headers(init.headers).has("Content-Type")).toBe(false);
  });
});
