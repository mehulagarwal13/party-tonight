import { describe, expect, it } from "vitest";
import { untilText } from "./useNow";

const NOW = new Date("2026-12-06T12:00:00Z").getTime();
const at = (mins: number) => new Date(NOW + mins * 60_000).toISOString();

describe("untilText", () => {
  it("counts down in the unit that reads best", () => {
    expect(untilText(at(0), NOW)).toBe("1m");
    expect(untilText(at(45), NOW)).toBe("45m");
    expect(untilText(at(190), NOW)).toBe("3h 10m");
    expect(untilText(at(60 * 28), NOW)).toBe("1d 4h");
  });
  it("is null once the party has started or when there is no time", () => {
    expect(untilText(at(-5), NOW)).toBeNull();
    expect(untilText(null, NOW)).toBeNull();
  });
});
