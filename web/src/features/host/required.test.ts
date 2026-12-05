import { describe, expect, it } from "vitest";
import type { PartyOut } from "../../lib/types";
import { firstIncompleteStep, stepProblems } from "./required";

const NOW = new Date("2026-12-10T12:00:00Z");
const done = {
  title: "Lo-fi night", type: "game_night", start_at: "2026-12-20T14:30:00Z", end_at: "2026-12-20T18:30:00Z",
  vibe_tags: ["chill"], description: "x".repeat(120), photos: [{ id: "1" }], venue_type: "home", area_label: "Hauz Khas",
  full_address: "12 Lane", capacity: 20, tiers: [{ quantity: 20 }], alcohol_policy: "none", min_age: 18,
} as unknown as PartyOut;
const without = (patch: object): PartyOut => ({ ...done, ...patch }) as PartyOut;
const fields = (step: number, p: PartyOut) => stepProblems(step, p, NOW).map((x) => x.field);

describe("what is missing on each step", () => {
  it("a finished listing has nothing missing and goes to Confirm", () => {
    for (let s = 1; s <= 5; s++) expect(stepProblems(s, done, NOW)).toEqual([]);
    expect(firstIncompleteStep(done, NOW)).toBe(6);
  });
  it("basics: name, type, times; the end must follow the start and the start must be ahead", () => {
    expect(fields(1, without({ title: "  ", type: null, start_at: null, end_at: null }))).toEqual(["title", "type", "start_at", "end_at"]);
    expect(fields(1, without({ end_at: "2026-12-20T10:00:00Z" }))).toEqual(["end_at"]);
    expect(fields(1, without({ start_at: "2026-12-01T10:00:00Z" }))).toEqual(["start_at"]);
  });
  it("vibe: 1 to 5 vibes, a description of 100 characters or more, at least one photo", () => {
    expect(fields(2, without({ vibe_tags: [], description: "short", photos: [] }))).toEqual(["vibe_tags", "description", "photos"]);
    expect(stepProblems(2, without({ description: "x".repeat(40) }), NOW)[0].message).toContain("40 so far");
    expect(fields(2, without({ vibe_tags: ["a", "b", "c", "d", "e", "f"] }))).toEqual(["vibe_tags"]);
    expect(fields(2, without({ description: "x".repeat(1001) }))).toEqual(["description"]);
  });
  it("place: venue type, area and address", () => {
    expect(fields(3, without({ venue_type: null, area_label: "", full_address: " " }))).toEqual(["venue_type", "area_label", "full_address"]);
  });
  it("tickets: at least one ticket type, and not more seats than guests", () => {
    expect(fields(4, without({ tiers: [] }))).toEqual(["tiers"]);
    expect(fields(4, without({ tiers: [{ quantity: 15 }, { quantity: 10 }] }))).toEqual(["tiers"]);
    expect(fields(4, without({ capacity: null }))).toEqual(["capacity"]);
  });
  it("rules: the minimum age must fit the alcohol policy", () => {
    expect(fields(5, without({ alcohol_policy: "byob", min_age: 18 }))).toEqual(["min_age"]);
  });
  it("sends the host to the first step that is not finished, never past it", () => {
    expect(firstIncompleteStep(undefined, NOW)).toBe(1);
    expect(firstIncompleteStep(without({ photos: [] }), NOW)).toBe(2);
    expect(firstIncompleteStep(without({ photos: [], tiers: [] }), NOW)).toBe(2);
    expect(firstIncompleteStep(without({ tiers: [] }), NOW)).toBe(4);
  });
});
