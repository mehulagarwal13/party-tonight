// The feed's filters: several choices at once, a Clear for each filter, and the two-button theme switch.
import { chromium } from "playwright-core";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const BASE = process.env.BASE ?? "http://localhost:5173";
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const step = (s) => console.log("STEP", s);
const shots = process.env.SHOTS;
let failed = false;

async function run(label, viewport) {
  const ctx = await browser.newContext({ viewport });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  try {
    step(`${label}: the feed loads`);
    await page.goto(BASE);
    await page.locator("a[href^='/p/']").first().waitFor();
    // party cards only: the "happening soon" strip links to parties too, and is not filtered
    const count = () => page.evaluate(() => [...document.querySelectorAll("a[href^='/p/']")].filter((a) => !a.closest("[aria-label='happening soon']")).length);
    await page.waitForLoadState("networkidle");
    const all = await count();
    const toggle = page.getByRole("button", { name: "Filters" }); // phones keep the filters behind this button
    if (await toggle.isVisible()) await toggle.click();

    step(`${label}: two vibes at once, shown on the button and in the link`);
    await page.getByRole("button", { name: /^Vibe/ }).click();
    const vibes = page.getByRole("group", { name: "Vibe" }).locator("label");
    await vibes.nth(0).click();
    await vibes.nth(1).click();
    await page.waitForFunction(() => new URLSearchParams(location.search).get("vibe")?.split(",").length === 2);
    await page.getByRole("button", { name: /^Vibe/ }).waitFor();
    if (shots) await page.screenshot({ path: `${shots}/filters-${label}-open.png` });
    await page.keyboard.press("Escape");
    await page.waitForTimeout(800);
    const two = await count();
    if (two > all) throw new Error("two vibes showed more parties than none");

    step(`${label}: a second filter, then clearing only the first`);
    await page.getByRole("button", { name: /^Price/ }).click();
    const prices = page.getByRole("group", { name: "Price" }).locator("label");
    await prices.nth(0).click();
    await prices.nth(1).click();
    await page.keyboard.press("Escape");
    await page.waitForFunction(() => new URLSearchParams(location.search).get("price")?.split(",").length === 2);
    await page.getByRole("button", { name: "Clear Vibe" }).click();
    await page.waitForFunction(() => !new URLSearchParams(location.search).has("vibe"));
    const url = new URL(page.url());
    if (url.searchParams.get("price")?.split(",").length !== 2) throw new Error("clearing Vibe also cleared Price");
    if (shots) await page.screenshot({ path: `${shots}/filters-${label}-price.png` });

    step(`${label}: Clear all`);
    await page.getByRole("button", { name: "Clear all" }).click();
    await page.waitForFunction(() => !location.search.includes("price"));
    await page.waitForTimeout(500);
    if ((await count()) !== all) throw new Error("after Clear all the full feed should be back");

    step(`${label}: the theme switch has light and dark only`);
    const group = page.getByRole("group", { name: "Appearance" }).first();
    if (await group.count()) {
      const buttons = await group.getByRole("button").count();
      if (buttons !== 2) throw new Error(`theme switch has ${buttons} buttons, wanted 2`);
      await group.getByRole("button", { name: /dark/i }).click();
    } else {
      await page.getByRole("button", { name: /^dark$/i }).first().click(); // phones: one button that flips the theme
    }
    if (await page.getByRole("button", { name: /device|system/i }).count()) throw new Error("the computer option is still there");
    if ((await page.evaluate(() => document.documentElement.dataset.theme)) !== "dark") throw new Error("dark did not apply");
    if (errors.length) throw new Error("page errors: " + errors.join(" | "));
  } catch (e) {
    console.log("FAIL", label, e.message.split("\n").slice(0, 3).join(" | "));
    if (shots) await page.screenshot({ path: `${shots}/filters-${label}-fail.png` });
    failed = true;
  }
  await ctx.close();
}

await run("phone", { width: 390, height: 844 });
await run("desktop", { width: 1280, height: 900 });
console.log(failed ? "FAILED" : "OK");
await browser.close();
process.exitCode = failed ? 1 : 0;
