import { describe, expect, it } from "vitest";
import { en } from "./en";
import { hi } from "./hi";
import { fill, pickLanguage, translate } from "./index";

describe("i18n", () => {
  it("has a Hindi text for every English key and nothing extra", () => {
    expect(Object.keys(hi).sort()).toEqual(Object.keys(en).sort());
  });
  it("keeps the same blanks in both languages, so numbers and names always fit", () => {
    const blanks = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join(",");
    for (const key of Object.keys(en) as (keyof typeof en)[]) expect(blanks(hi[key]), key).toBe(blanks(en[key]));
  });
  it("never leaves a Hindi text empty", () => {
    for (const [key, text] of Object.entries(hi)) expect(text.trim().length, key).toBeGreaterThan(0);
  });
  it("fills blanks and leaves unknown ones visible", () => {
    expect(fill("{n} seats left", { n: 3 })).toBe("3 seats left");
    expect(fill("Hi {name}", {})).toBe("Hi {name}");
    expect(translate("hi", "seats.few", { n: 2 })).toBe("सिर्फ़ 2 सीटें बाक़ी");
    expect(translate("en", "seats.few", { n: 2 })).toBe("Only 2 seats left");
  });
  it("chooses the saved language, then the browser's, then English", () => {
    expect(pickLanguage("hi", "en-IN")).toBe("hi");
    expect(pickLanguage("en", "hi-IN")).toBe("en");
    expect(pickLanguage(null, "hi-IN")).toBe("hi");
    expect(pickLanguage(null, "en-US")).toBe("en");
    expect(pickLanguage("fr", undefined)).toBe("en");
  });
});
