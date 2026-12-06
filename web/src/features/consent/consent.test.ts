// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, setConsentHandler } from "../../lib/api";

const needed = () => new Response(JSON.stringify({ code: "consent_required", message: "Sign first", fields: { kind: "guest_party_waiver", party_id: "p1" } }), { status: 409 });

afterEach(() => {
  setConsentHandler(null);
  vi.unstubAllGlobals();
});

describe("consent_required", () => {
  it("opens the signing sheet and repeats the call once the person has signed", async () => {
    let signed = false;
    vi.stubGlobal("fetch", async () => (signed ? new Response('{"ok":1}') : needed()));
    const asked: unknown[] = [];
    setConsentHandler(async (kind, partyId) => { asked.push([kind, partyId]); signed = true; return true; });
    expect(await api("/bookings", { method: "POST", body: "{}" })).toEqual({ ok: 1 });
    expect(asked).toEqual([["guest_party_waiver", "p1"]]);
  });

  it("fails with the server's message when the person closes the sheet", async () => {
    vi.stubGlobal("fetch", async () => needed());
    setConsentHandler(async () => false);
    await expect(api("/bookings")).rejects.toMatchObject({ code: "consent_required", status: 409 } satisfies Partial<ApiError>);
  });
});
