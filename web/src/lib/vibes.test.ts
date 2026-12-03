import { describe, expect, it } from "vitest";
import { vibeLabel } from "./vibes";

describe("vibeLabel", () => {
  it("puts an emoji in front of known vibes and leaves others alone", () => {
    expect(vibeLabel("rooftop")).toBe("🌆 rooftop");
    expect(vibeLabel("something-new")).toBe("something-new");
  });
});
