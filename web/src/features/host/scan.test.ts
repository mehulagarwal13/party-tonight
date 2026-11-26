import { describe, expect, it } from "vitest";
import { ApiError } from "../../lib/api";
import { classifyScanError } from "../../lib/native";
import { createCooldown, resultFromError } from "./scan";

describe("resultFromError", () => {
  it.each([
    ["already_checked_in", "warn"],
    ["too_early", "warn"],
    ["not_confirmed", "error"],
    ["invalid_ticket", "error"],
    ["ended", "error"],
    ["party_not_live", "error"],
  ])("maps %s to a %s card with the server's message", (code, tone) => {
    const r = resultFromError(new ApiError(409, code, "Asha was already checked in (19:40 UTC)."));
    expect(r.tone).toBe(tone);
    expect(r.detail).toBe("Asha was already checked in (19:40 UTC).");
    expect(r.title.length).toBeGreaterThan(3);
  });
  it("handles an unknown error code and a lost connection", () => {
    expect(resultFromError(new ApiError(500, "internal_error", "Something went wrong."))).toMatchObject({ tone: "error", title: "Could not check in" });
    expect(resultFromError(new TypeError("Failed to fetch"))).toMatchObject({ tone: "error", title: "No connection" });
  });
});

describe("createCooldown", () => {
  it("ignores the same code inside the window and accepts it after", () => {
    let t = 1000;
    const accept = createCooldown(1500, () => t);
    expect(accept("A")).toBe(true);
    t = 1400;
    expect(accept("A")).toBe(false);
    t = 2499;
    expect(accept("A")).toBe(false);
    t = 2500; // exactly 1.5 s after the first accepted scan
    expect(accept("A")).toBe(true);
  });
  it("accepts a different code immediately", () => {
    let t = 0;
    const accept = createCooldown(1500, () => t);
    expect(accept("A")).toBe(true);
    t = 10;
    expect(accept("B")).toBe(true);
    expect(accept("A")).toBe(false);
  });
});

describe("classifyScanError", () => {
  it("tells a denied permission from a missing camera", () => {
    expect(classifyScanError({ name: "NotAllowedError", message: "Permission denied" })).toBe("denied");
    expect(classifyScanError("Permission dismissed")).toBe("denied");
    expect(classifyScanError({ name: "NotFoundError", message: "Requested device not found" })).toBe("unavailable");
    expect(classifyScanError(new Error("boom"))).toBe("unavailable");
    expect(classifyScanError(undefined)).toBe("unavailable");
  });
});
