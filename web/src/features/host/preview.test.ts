import { describe, expect, it } from "vitest";
import type { Me, PartyOut } from "../../lib/types";
import { FIELD_STEP, MIN_AGE_FOR, STEP_NAMES } from "./options";
import { previewItem } from "./preview";
import { isLocked } from "./steps/types";

const host = { username: "asha", full_name: "Asha Kapoor", photo_url: null, rating_avg: 4.5, rating_count: 3 } as Me;
const party = {
  id: "p1", slug: null, title: "Lo-fi night", area_label: "Hauz Khas", start_at: "2026-12-20T14:30:00Z", end_at: "2026-12-20T18:30:00Z",
  vibe_tags: ["chill"], capacity: 20, min_age: 21, alcohol_policy: "byob", locked_fields: ["title"],
  photos: [{ id: "a", url: "/media/x.webp" }],
  tiers: [{ id: "t1", name: "Early", price_paise: 30000, quantity: 5, sold: 5, held: 0 }, { id: "t2", name: "Regular", price_paise: 50000, quantity: 15, sold: 3, held: 2 }],
} as unknown as PartyOut;

describe("previewItem", () => {
  it("shows the cheapest price, seats left and the host the way the feed does", () => {
    const item = previewItem(party, host);
    expect(item).toMatchObject({ title: "Lo-fi night", price_from_paise: 30000, seats_left: 10, capacity: 20, sold_out: false, slug: "preview", cover_url: "/media/x.webp" });
    expect(item.host).toEqual({ username: "asha", first_name: "Asha", photo_url: null, rating_avg: 4.5, rating_count: 3, verified: false, member_since: null, superhost: false });
  });
  it("copes with an empty draft", () => {
    const item = previewItem({ ...party, title: "", tiers: [], photos: [], capacity: null } as unknown as PartyOut, host);
    expect(item).toMatchObject({ title: "Your party", price_from_paise: 0, seats_left: 0, sold_out: false, cover_url: null });
  });
  it("is sold out when every seat is taken", () => {
    const full = { ...party, tiers: [{ ...party.tiers[0], sold: 5 }] } as PartyOut;
    expect(previewItem(full, host).sold_out).toBe(true);
  });
});

describe("editor options", () => {
  it("knows the minimum age for each alcohol policy", () => {
    expect(MIN_AGE_FOR).toMatchObject({ none: 18, byob: 21, licensed_venue: 25 });
  });
  it("sends every validation field to a real step", () => {
    for (const { step } of Object.values(FIELD_STEP)) {
      expect(step).toBeGreaterThanOrEqual(1);
      expect(step).toBeLessThanOrEqual(STEP_NAMES.length);
    }
  });
  it("reads locked fields from the party", () => {
    expect(isLocked(party, "title")).toBe(true);
    expect(isLocked(party, "description")).toBe(false);
    expect(isLocked(undefined, "title")).toBe(false);
  });
});
