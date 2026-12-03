import { describe, expect, it } from "vitest";
import { feedQuery, seatsInfo, toggleParam } from "./format";

describe("seatsInfo", () => {
  it("describes availability", () => {
    expect(seatsInfo(0, 20)).toEqual({ text: "Sold out", tone: "none", filled: 100 });
    expect(seatsInfo(1, 20).text).toBe("Only 1 seat left");
    expect(seatsInfo(4, 40)).toMatchObject({ text: "Only 4 seats left", tone: "few" });
    expect(seatsInfo(10, 20)).toEqual({ text: "10 seats left", tone: "ok", filled: 50 });
    expect(seatsInfo(8, 40).tone).toBe("few"); // 20% or less is "few" even above 5 seats
  });
});

describe("feed filters in the URL", () => {
  it("builds the API query from known filters only", () => {
    const q = feedQuery(new URLSearchParams("when=weekend&vibe=chill&junk=1&area=%20saket%20"));
    expect(new URLSearchParams(q).get("when")).toBe("weekend");
    expect(new URLSearchParams(q).get("area")).toBe("saket");
    expect(new URLSearchParams(q).has("junk")).toBe(false);
    expect(new URLSearchParams(q).get("limit")).toBe("12");
  });
  it("adds the cursor", () => {
    expect(new URLSearchParams(feedQuery(new URLSearchParams(), "abc")).get("cursor")).toBe("abc");
  });
  it("toggles a filter on and off, and replaces another value", () => {
    let p = toggleParam(new URLSearchParams(), "vibe", "chill");
    expect(p.get("vibe")).toBe("chill");
    p = toggleParam(p, "vibe", "techno");
    expect(p.get("vibe")).toBe("techno");
    p = toggleParam(p, "vibe", "techno");
    expect(p.has("vibe")).toBe(false);
    expect(toggleParam(new URLSearchParams("when=tonight"), "when", "").has("when")).toBe(false);
  });
});

import { bookState, cardPhotos, clearSheetFilters, sheetActive } from "./format";

describe("bookState", () => {
  const tier = { on_sale: true, seats_left: 3 };
  it("blocks booking for unavailable parties, with the right reason", () => {
    expect(bookState({ status: "cancelled", sold_out: false, tiers: [tier] }).label).toBe("Cancelled");
    expect(bookState({ status: "completed", sold_out: false, tiers: [tier] }).label).toBe("Event has ended");
    expect(bookState({ status: "live", sold_out: false, tiers: [{ ...tier, on_sale: false }] })).toMatchObject({ label: "Sales ended", enabled: false });
  });
  it("lets people book, ask to join, or join the waitlist when sold out", () => {
    expect(bookState({ status: "live", sold_out: false, booking_mode: "instant", tiers: [tier] })).toEqual({ label: "Book", enabled: true, kind: "book" });
    expect(bookState({ status: "live", sold_out: false, booking_mode: "request", tiers: [tier] })).toMatchObject({ label: "Ask to join", kind: "request" });
    expect(bookState({ status: "live", sold_out: true, tiers: [{ ...tier, seats_left: 0 }] })).toEqual({ label: "Join the waitlist", enabled: true, kind: "waitlist" });
  });
});

describe("cardPhotos", () => {
  it("uses the swipeable list when there is one, else just the cover, else nothing", () => {
    expect(cardPhotos({ photos: ["/a", "/b"], cover_url: "/a" })).toEqual(["/a", "/b"]);
    expect(cardPhotos({ photos: [], cover_url: "/a" })).toEqual(["/a"]);
    expect(cardPhotos({ cover_url: null })).toEqual([]);
  });
});

describe("pill filters", () => {
  it("counts the pill filters but not search or near-me", () => {
    expect(sheetActive(new URLSearchParams("q=jazz&lat=28.61&lng=77.20&radius_km=5"))).toEqual([]);
    expect(sheetActive(new URLSearchParams("when=tonight&max_price=50000&vibe=rooftop&on=2026-12-05"))).toEqual(["when", "on", "max_price", "vibe"]);
  });
  it("clears the pill filters and leaves search and near-me", () => {
    const p = new URLSearchParams("when=next_week&size=small&alcohol=byob&q=jazz&lat=28.61&lng=77.20");
    expect(clearSheetFilters(p).toString()).toBe("q=jazz&lat=28.61&lng=77.20");
  });
});
