import { describe, expect, it } from "vitest";
import { clock, remaining } from "./useCountdown";

describe("countdown", () => {
  it("counts down from the server's number and never goes below zero", () => {
    expect(remaining(600, 1000, 1000)).toBe(600);
    expect(remaining(600, 1000, 31_000)).toBe(570);
    expect(remaining(600, 1000, 601_000)).toBe(0);
    expect(remaining(600, 1000, 9_999_999)).toBe(0);
  });
  it("is not fooled by a clock that was wrong before the data arrived", () => {
    // only the time since the number ARRIVED matters, whatever Date.now() was before
    expect(remaining(120, 5_000_000, 5_030_000)).toBe(90);
  });
  it("formats minutes and hours", () => {
    expect(clock(600)).toBe("10:00");
    expect(clock(59)).toBe("0:59");
    expect(clock(7200)).toBe("2:00:00");
    expect(clock(3725)).toBe("1:02:05");
  });
});
