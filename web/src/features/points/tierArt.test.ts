import { describe, expect, it } from "vitest";
import { art, isFoil, RARITY_COLOR, TIER_ART } from "./tierArt";

describe("tier art", () => {
  it("has art for each of the eight tiers the server names", () => {
    const keys = ["wallflower", "plus_one", "butterfly", "regular", "insider", "main_character", "headliner", "legend"];
    expect(Object.keys(TIER_ART)).toEqual(keys);
    for (const k of keys) expect(art(k).emoji.length).toBeGreaterThan(0);
  });
  it("falls back to the first card for a tier it does not know", () => {
    expect(art("not_a_tier")).toBe(TIER_ART.wallflower);
  });
  it("gives rare cards and above the foil sheen, and every rarity a colour", () => {
    expect(["common", "uncommon", "rare", "epic", "legendary"].map(isFoil)).toEqual([false, false, true, true, true]);
    expect(Object.keys(RARITY_COLOR)).toHaveLength(5);
  });
});
