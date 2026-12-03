import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const css = readFileSync(new URL("./index.css", import.meta.url), "utf8");

function vars(block: string): Record<string, string> {
  return Object.fromEntries([...block.matchAll(/--([a-z-]+):\s*(#[0-9a-f]{6})/gi)].map((m) => [m[1], m[2]]));
}
const light = vars(css.split("@media")[0]);
const dark = vars(css.split("@media")[1].split("@theme")[0]);

function lum(hex: string): number {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
const contrast = (a: string, b: string) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

describe.each([["light", light], ["dark", dark]])("%s theme contrast (WCAG AA 4.5:1)", (_n, t) => {
  it.each([
    ["text", "background"],
    ["text", "surface"],
    ["text-muted", "background"],
    ["text-muted", "surface"],
    ["on-primary", "primary"],
    ["on-accent", "accent"],
    ["danger", "surface"],
    ["success", "surface"],
    ["warning", "surface"],
  ])("%s on %s", (fg, bg) => {
    expect(contrast(t[fg], t[bg])).toBeGreaterThanOrEqual(4.5);
  });
});

describe("the theme switch", () => {
  it("forces dark with exactly the colours the device-dark theme uses", () => {
    const forced = vars(css.slice(css.indexOf(':root[data-theme="dark"]')).split("@theme")[0]);
    expect(forced).toEqual(dark);
  });
});
