// Real-browser check of offers at 390 px: an admin launches one, a guest sees the strip, the card badge,
// the party banner and the checkout price, then books with it. Needs the API and web dev servers and a
// freshly seeded database, and an API started with ENFORCE_TRUST_GATES=false (the guest it registers is not verified)
// freshly seeded database (see docs/PLAN-LAUNCH.md). BASE, API, CHROME and SHOTS come from the environment.
import { chromium } from "playwright-core";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const BASE = process.env.BASE ?? "http://localhost:5173";
// The e-sign sheet opens for each agreement we still owe: read to the end, tick, choose, type the name, sign.
async function signAgreements(page, name) {
  for (let i = 0; i < 4; i++) {
    const sign = page.getByRole("button", { name: "I agree and sign" });
    try { await sign.waitFor({ state: "visible", timeout: i === 0 ? 8000 : 5000 }); } catch { return; }
    const dialog = page.getByRole("dialog").filter({ has: sign });
    await dialog.locator("div.overflow-y-auto").evaluate((el) => { el.scrollTop = el.scrollHeight; });
    await page.waitForTimeout(300);
    for (const box of await dialog.locator('input[type="checkbox"]').all()) await box.check();
    for (const group of await dialog.getByRole("radiogroup").all()) await group.locator('input[type="radio"]').first().check();
    await dialog.getByLabel("Type your full name to sign").fill(name);
    await sign.click();
    await sign.waitFor({ state: "hidden", timeout: 10000 });
  }
}
const API = process.env.API ?? "http://localhost:8000";
const SHOTS = process.env.SHOTS;
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const errors = [];
const step = (s) => console.log("STEP", s);
async function newPage(name) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(`${name} pageerror: ${e.message}`));
  return page;
}
const shot = async (page, name, full = false) => SHOTS && (await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: full }));
async function login(page, email, password) {
  await page.goto(BASE + "/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(BASE + "/");
}
try {
  step("admin launches an offer");
  const a = await newPage("admin");
  await login(a, "admin@example.com", "password123");
  await a.goto(BASE + "/admin");
  await a.getByRole("button", { name: "Offers", exact: true }).click();
  await a.getByRole("button", { name: "New offer" }).click();
  await a.getByLabel("Title").fill("Weekend flash sale");
  await a.getByLabel("Budget (rupees, blank = no cap)").fill("5000");
  await a.getByText("A ₹500 booking costs").waitFor();
  await shot(a, "offers-admin-form", true);
  await a.getByRole("button", { name: "Launch offer" }).click();
  await a.getByText("Weekend flash sale").first().waitFor();
  await a.getByRole("button", { name: "Pause" }).waitFor();
  await shot(a, "offers-admin-list", true);
  if (await a.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error("admin offers scrolls sideways");

  step("a guest sees the strip, the badge and the banner");
  const stamp = Date.now().toString().slice(-6);
  const email = `of${stamp}@example.com`;
  const reg = await fetch(`${API}/api/v1/auth/register`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email, password: "password123", username: `of_${stamp}`, full_name: "Offer Guest", dob: "1995-01-01", accepted_terms: true }) });
  if (reg.status !== 201) throw new Error("register " + reg.status);
  const g = await newPage("guest");
  await login(g, email, "password123");
  await g.goto(BASE + "/");
  await g.getByLabel("Offers").getByText("Weekend flash sale").waitFor();
  await g.getByLabel("Offers").getByText(/Ends in \d\d:\d\d:\d\d|Ends in \dd/).waitFor();
  await g.getByText(/₹100 OFF|20% OFF/).first().waitFor();
  await shot(g, "offers-home");
  if (await g.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error("home scrolls sideways");
  await g.getByLabel("Offers").getByRole("link").first().click();
  await g.getByRole("heading", { name: "Weekend flash sale" }).waitFor();
  await shot(g, "offers-page");
  await g.goBack();
  const first = g.locator('a[href^="/p/"]').first();
  const href = await first.getAttribute("href");
  await g.goto(BASE + href);
  await g.getByLabel("Offer", { exact: true }).waitFor();
  await shot(g, "offers-party");

  step("the checkout shows the offer and the booking holds it");
  await g.goto(BASE + href + "/book");
  await g.getByText(/Offer applied: you save ₹\d+/).waitFor();
  await shot(g, "offers-checkout-quote", true);
  await g.getByRole("button", { name: /Reserve seats/ }).click();
  await signAgreements(g, "Offer Guest");
  await g.waitForTimeout(2500);
  await shot(g, "offers-after-reserve", true);
  await g.getByText("Offer applied", { exact: true }).waitFor({ timeout: 10000 });
  await shot(g, "offers-checkout-pay", true);
  console.log("OK");
} catch (e) {
  console.error("FAIL", e);
  process.exitCode = 1;
} finally {
  if (errors.length) console.error("PAGE ERRORS", errors);
  await browser.close();
}
