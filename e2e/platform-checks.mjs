// Real-browser checks of the whole product. Needs: API and web dev servers running, a freshly seeded
// database (python -m app.scripts.seed), and Chrome installed. Settings come from the environment:
//   BASE=http://localhost:5173  API=http://localhost:8000  CHROME=/path/to/chrome  API_LOG=api.log
import { chromium } from "playwright-core";
import fs from "node:fs";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");
const photo = (name) => ({ name, mimeType: "image/png", buffer: PNG });
const BASE = process.env.BASE ?? "http://localhost:5173";
const API = process.env.API ?? "http://localhost:8000";
const LOG = process.env.API_LOG ?? "api.log"; // where the dev API prints its (console) emails
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const errors = [];
const step = (s) => console.log("STEP", s);
async function newPage(name) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(`${name} pageerror: ${e.message}`));
    return page;
}
async function login(page, email, password) {
  await page.goto(BASE + "/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}
try {
  step("password reset by link");
  const stamp = Date.now().toString().slice(-6);
  const email = `pw${stamp}@example.com`;
  const reg = await fetch(`${API}/api/v1/auth/register`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email, password: "password123", username: `pw_${stamp}`, full_name: "Pw User", dob: "1995-01-01", accepted_terms: true }) });
  if (reg.status !== 201) throw new Error("register " + reg.status);
  const p1 = await newPage("pw");
  await p1.goto(BASE + "/login");
  await p1.getByRole("link", { name: "Forgot your password?" }).click();
  await p1.getByRole("heading", { name: "Reset your password" }).waitFor();
  await p1.getByLabel("Email").fill(email);
  const logStart = fs.existsSync(LOG) ? fs.statSync(LOG).size : 0; // only look at emails sent from now on
  await p1.getByRole("button", { name: "Send me a link" }).click();
  await p1.getByText("we have sent a link").waitFor();
  let m = null; // the email goes through the outbox: the worker sends it within a few seconds
  for (let i = 0; i < 30 && !m; i++) {
    await new Promise((r) => setTimeout(r, 500));
    m = [...fs.readFileSync(LOG, "utf8").slice(logStart).matchAll(/reset-password\?token=([\w-]+)/g)].pop() ?? null;
  }
  if (!m) throw new Error("no reset link in the email log");
  await p1.goto(BASE + "/reset-password?token=" + m[1]);
  await p1.getByLabel("New password").fill("brand-new-pass-1");
  await p1.getByRole("button", { name: "Change password" }).click();
  await p1.getByText("Password changed").waitFor();
  await login(p1, email, "brand-new-pass-1");
  await p1.waitForURL(BASE + "/");
  step("old link cannot be reused");
  await p1.context().clearCookies();
  const again = await fetch(`${API}/api/v1/auth/password/reset`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ token: m[1], password: "another-pass-123" }) });
  if (again.status !== 400) throw new Error("reuse allowed " + again.status);

  step("seeded host dashboard, guest list and scanner");
  let h = null;
  for (let i = 1; i <= 8 && !h; i++) {
    const cand = await newPage("host" + i);
    await login(cand, `host${i}@seed.example`, "password123");
    await cand.waitForURL(BASE + "/");
    await cand.goto(BASE + "/host");
    await cand.waitForLoadState("networkidle");
    if (await cand.locator("a[href^='/host/p/']:not([href$='/guests']):not([href$='/scan']):not([href$='/edit'])").count()) h = cand;
  }
  if (!h) throw new Error("no seeded host owns a party");
  await h.locator("a[href^='/host/p/']:not([href$='/guests']):not([href$='/scan']):not([href$='/edit'])").first().click();
  await h.waitForURL(/\/host\/p\//);
  const id = h.url().split("/host/p/")[1].split(/[/?]/)[0];
  await h.getByText("How it is doing").waitFor();
  step("host tools: updates, door team, repeat, discount codes, earnings, guest list download");
  await h.getByRole("heading", { name: "Update your guests" }).waitFor();
  await h.getByRole("heading", { name: "Door team" }).waitFor();
  await h.getByRole("heading", { name: "Repeat this party" }).waitFor();
  await h.getByLabel("Update for your guests").fill("Doors open at 7:30. Parking is on the left.");
  await h.getByRole("button", { name: "Send to everyone with a ticket" }).click();
  await h.getByText("Doors open at 7:30. Parking is on the left.").waitFor();
  await h.goto(BASE + "/host/codes");
  const code = "E2E" + Date.now().toString().slice(-6);
  await h.getByLabel("Code", { exact: true }).fill(code);
  await h.getByRole("button", { name: "Create code" }).click();
  await h.getByText(code).first().waitFor();
  await h.goto(BASE + "/host/earnings");
  await h.getByRole("heading", { name: "Earnings" }).waitFor();
  await h.goto(BASE + "/host/p/" + id + "/guests");
  await h.getByRole("button", { name: /Download CSV/ }).waitFor();
  const [download] = await Promise.all([h.waitForEvent("download"), h.getByRole("button", { name: /Download CSV/ }).click()]);
  if (!(download.suggestedFilename() ?? "").endsWith(".csv")) throw new Error("guest list did not download as a csv");
  await h.goto(BASE + "/host/p/" + id);
  step("a door link lets a friend open the scanner without signing in, and can be switched off");
  await h.getByLabel("Who is it for?").fill("E2E helper");
  await h.getByRole("button", { name: "Make link" }).click();
  const linkText = await h.locator("p.font-mono").innerText();
  const friend = await newPage("friend");
  await friend.goto(linkText.trim());
  await friend.getByText("Door: E2E helper").waitFor();
  await friend.getByText(/of \d+ guests checked in/).waitFor();
  await h.getByRole("button", { name: "Switch off" }).click();
  await h.getByText("E2E helper", { exact: true }).waitFor({ state: "detached" });
  await friend.reload();
  await friend.getByText("This door link has stopped working").waitFor();
  await h.goto(`${BASE}/host/p/${id}/guests`);
  await h.waitForLoadState("networkidle");
  await h.goto(`${BASE}/host/p/${id}/scan`);
  await h.waitForLoadState("networkidle");

  step("admin screens load");
  const a = await newPage("admin");
  await login(a, "admin@example.com", "password123");
  await a.waitForURL(BASE + "/");
  await a.goto(BASE + "/admin");
  await a.getByRole("heading", { name: "Waiting for the team" }).waitFor();
  await a.getByLabel("Business numbers").waitFor();
  if (process.env.SHOTS) await a.screenshot({ path: `${process.env.SHOTS}/admin-overview.png`, fullPage: true });
  for (const tab of ["Overview", "Listings", "Find a listing", "People verification", "Reports", "Users", "Bookings", "Reviews", "Finance", "Payouts", "Payments", "Fees", "Chargebacks", "Support", "Funnel", "Promo codes", "Offers", "Switches", "Health", "Audit log"]) {
    await a.getByRole("button", { name: tab, exact: true }).click();
    await a.waitForLoadState("networkidle");
    const broken = await a.getByText("Could not load this list").count();
    if (broken) throw new Error("admin tab failed: " + tab);
  }
  console.log("OK");
} catch (e) {
  console.log("FAIL", e.message.split("\n").slice(0, 4).join(" | "));
  process.exitCode = 1;
}
console.log("ERRORS", JSON.stringify(errors));
await browser.close();
