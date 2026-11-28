import { describe, expect, it } from "vitest";
import { fromLocalInput, toLocalInput } from "./datetime";
import { formatPrice, rupeesToPaise } from "./money";

describe("money", () => {
  it("converts rupees to paise without float drift", () => {
    expect(rupeesToPaise(699)).toBe(69900);
    expect(rupeesToPaise(0.1 + 0.2)).toBe(30); // 0.30000000000000004 rupees
    expect(rupeesToPaise(19.99)).toBe(1999);
  });
  it("formats prices", () => {
    expect(formatPrice(0)).toBe("Free");
    expect(formatPrice(69900)).toBe("₹699");
    expect(formatPrice(150000)).toBe("₹1,500");
    expect(formatPrice(4950)).toBe("₹49.50");
  });
});

describe("datetime-local", () => {
  it("round-trips through UTC in any time zone", () => {
    const local = "2026-12-05T20:30";
    expect(toLocalInput(fromLocalInput(local))).toBe(local);
    expect(fromLocalInput(local).endsWith("Z")).toBe(true);
  });
  it("handles empty values", () => {
    expect(toLocalInput(null)).toBe("");
    expect(toLocalInput(undefined)).toBe("");
  });
});
