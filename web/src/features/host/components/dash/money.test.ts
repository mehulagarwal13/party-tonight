import { describe, expect, it } from "vitest";
import { compactRupees, rupees } from "./money";

describe("dashboard money", () => {
  it("shows zero as ₹0, never Free", () => {
    expect(rupees(0)).toBe("₹0");
    expect(rupees(150000)).toBe("₹1,500");
  });
  it("shortens chart labels", () => {
    expect(compactRupees(85000)).toBe("₹850");
    expect(compactRupees(120000)).toBe("₹1.2k");
    expect(compactRupees(1250000)).toBe("₹13k");
    expect(compactRupees(14000000)).toBe("₹1.4L");
  });
});
