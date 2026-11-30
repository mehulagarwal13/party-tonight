// Accessibility scan of the main public screens with axe-core, in a real browser, on a phone-sized
// screen. Fails on serious or critical problems. Needs the same setup as the other scripts.
import { chromium } from "playwright-core";
import fs from "node:fs";
import { createRequire } from "node:module";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const BASE = process.env.BASE ?? "http://localhost:5173";
const axeSource = fs.readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
let failed = 0;

async function scan(scheme, label, path) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, colorScheme: scheme });
  const page = await ctx.newPage();
  await page.goto(BASE + path);
  await page.waitForLoadState("networkidle");
  await page.locator("main").first().waitFor();
  await page.evaluate(axeSource);
  const result = await page.evaluate(async () => {
    const r = await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] });
    return r.violations.map((v) => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.slice(0, 3).map((n) => n.target.join(" ")) }));
  });
  const bad = result.filter((v) => v.impact === "serious" || v.impact === "critical");
  console.log(bad.length ? "FAIL" : "ok  ", scheme.padEnd(5), label, `(${result.length} issues, ${bad.length} serious)`);
  for (const v of result) console.log(`   ${v.impact?.padEnd(8)} ${v.id}: ${v.help}\n            ${v.nodes.join(" | ")}`);
  failed += bad.length ? 1 : 0;
  await ctx.close();
}

const probe = await browser.newPage();
await probe.goto(BASE);
await probe.locator("a[href^='/p/']").first().waitFor();
const party = await probe.locator("a[href^='/p/']").first().getAttribute("href");
await probe.close();

for (const scheme of ["light", "dark"]) {
  for (const [label, path] of [["home", "/"], ["a party", party], ["sign in", "/login"], ["sign up", "/register"], ["help", "/help"], ["about", "/about"], ["terms", "/terms"]]) {
    await scan(scheme, label, path);
  }
}
await browser.close();
process.exitCode = failed ? 1 : 0;
