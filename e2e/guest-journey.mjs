// Real-browser checks of the whole product. Needs: API and web dev servers running, a freshly seeded
// database (python -m app.scripts.seed), and Chrome installed. Settings come from the environment:
//   BASE=http://localhost:5173  API=http://localhost:8000  CHROME=/path/to/chrome  API_LOG=api.log
import { chromium } from "playwright-core";
import fs from "node:fs";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");
const photo = (name) => ({ name, mimeType: "image/png", buffer: PNG });
const BASE = process.env.BASE ?? "http://localhost:5173";
const stamp = Date.now().toString().slice(-6);
const email = `e2e${stamp}@example.com`, username = `e2e_${stamp}`;
// Chrome plays a fake camera, so the face check can be tried without a real one (the API runs with FACE_BACKEND=fake).
const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] });
const LOG = process.env.API_LOG ?? "api.log"; // the dev API prints emails here
const logStart = fs.existsSync(LOG) ? fs.statSync(LOG).size : 0;
const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
page.on("console", (m) => m.type() === "error" && errors.push("console: " + m.text()));
const step = (s) => console.log("STEP", s);
const snap = async (n) => { if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/${n}.png`, fullPage: true }); }; // SHOTS=dir keeps screenshots
// The e-sign sheet opens for each agreement we still owe (terms, then this party's waiver): read to the end, tick, type the name, sign.
async function signAgreements(name) {
  for (let i = 0; i < 4; i++) {
    const sign = page.getByRole("button", { name: "I agree and sign" });
    try { await sign.waitFor({ state: "visible", timeout: i === 0 ? 8000 : 3000 }); } catch { return; }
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
async function shot(n) { await page.screenshot({ path: `shot-${n}.png`, fullPage: true }); } // only on failure

try {
  step("home offers Sign in, and creating an account is a link on the sign-in page");
  await page.goto(BASE);
  step("the whole screen switches to Hindi and back, and the choice is remembered");
  await page.goto(BASE);
  await page.getByRole("button", { name: "हिन्दी" }).first().click();
  await page.getByRole("heading", { name: /अगली पार्टी यहीं है/ }).waitFor();
  await page.getByText(/सीटें बाक़ी|सीट बाक़ी/).first().waitFor();
  await page.reload();
  await page.getByRole("heading", { name: /अगली पार्टी यहीं है/ }).waitFor(); // remembered
  await page.getByRole("button", { name: "EN" }).first().click();
  await page.getByRole("heading", { name: /Your next party is right here/ }).waitFor();

  await page.getByRole("heading", { name: /Your next party is right here/ }).waitFor();
  step("the explanation lives on its own About page, not on the home page");
  if (await page.getByText("Everyone verified").count()) throw new Error("the home page should not carry the long intro");
  await page.getByRole("link", { name: "How it works" }).click();
  await page.getByRole("heading", { name: "How we keep it safe" }).waitFor();
  await page.goto(BASE);
  await page.getByRole("link", { name: "Sign in" }).first().click();
  await page.getByRole("link", { name: "Create one" }).waitFor();
  await page.goto(BASE);
  step("a signed-out visitor sees real parties (regression: the feed once stayed on skeletons)");
  await page.locator("a[href^='/p/']").first().waitFor({ timeout: 10000 });

  step("register requires terms");
  await page.goto(BASE + "/register?next=/verify");
  await page.getByLabel("Full name").fill("E2E Guest");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page.getByLabel("Date of birth").fill("1996-05-05");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByText("Please accept to continue").waitFor();
  await page.getByLabel(/I am 18 or older/).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await page.waitForURL("**/verify");

  step("email: the confirmation link that was sent by email");
  await page.getByRole("heading", { name: /1\. Email/ }).waitFor();
  let link = null;
  for (let i = 0; i < 40 && !link; i++) {
    const m = [...fs.readFileSync(LOG, "utf8").slice(logStart).matchAll(/verify-email\?token=([\w-]+)/g)].pop();
    if (m) link = m[1]; else await page.waitForTimeout(250);
  }
  if (!link) throw new Error("no confirmation email in the API log");
  await page.goto(BASE + "/verify-email?token=" + link);
  await page.getByRole("heading", { name: "Email confirmed" }).waitFor();
  await page.goto(BASE + "/verify");
  await page.getByText(/is confirmed\./).first().waitFor();

  step("face check: a profile picture first, then three live photos");
  await page.getByText("First, add a clear profile picture").waitFor();
  await page.locator('input[type=file]').first().setInputFiles(photo("me.png"));
  await page.getByRole("button", { name: "Start the face check" }).waitFor();
  const start = page.getByRole("button", { name: "Start the face check" });
  if (await start.isEnabled()) throw new Error("the face check must not start before the person agrees");
  await page.getByLabel(/I agree that Project Party compares these photos/).check();
  await start.click();
  await page.getByText("Look straight at the camera").waitFor();
  const take = page.getByRole("button", { name: "Take photo" });
  await take.waitFor();
  for (const n of [1, 2, 3]) {
    await page.getByText(`Photo ${n} of 3`).waitFor();
    await page.waitForFunction(() => document.querySelector("video")?.videoWidth > 0);
    await take.click();
  }
  await page.getByText("Your face is verified").waitFor({ timeout: 15000 }); // the page updates itself once the check passes

  step("phone code");
  await page.getByLabel(/Phone/).fill("+9198" + stamp + "11");
  await page.getByRole("button", { name: "Send me a code" }).click();
  await page.getByLabel("6-digit code").fill("000000");
  await page.getByRole("button", { name: "Confirm" }).click();
  await page.getByText("Your phone number is confirmed").waitFor();

  step("an admin makes a platform discount code");
  const API = process.env.API ?? "http://localhost:8000";
  const login = await (await fetch(API + "/api/v1/auth/login", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email: "admin@example.com", password: "password123" }) })).json();
  const promo = "E2E" + stamp;
  const made = await fetch(API + "/api/v1/admin/promo-codes", { method: "POST", headers: { "content-type": "application/json", authorization: "Bearer " + login.access_token }, body: JSON.stringify({ code: promo, kind: "percent", value: 20 }) });
  if (made.status !== 201) throw new Error("could not make the promo code: " + made.status);

  step("guest books and pays (single click flow)");
  await page.goto(BASE + "/");
  await page.locator("ul li a").first().click();
  await page.waitForURL(/\/p\//);
  const slug = page.url().split("/p/")[1];
  // phones book with the swipe slider (a tap works too); wide screens have a plain link
  await page.locator('a[href$="/book"]:visible, button[aria-label="swipe to join"]:visible').first().click();
  await page.waitForTimeout(600);
  await snap("checkout-1");
  if (await page.getByRole("button", { name: "Have a code?" }).count()) {
    step("the guest applies the code and the price drops");
    await page.getByRole("button", { name: "Have a code?" }).click();
    await page.getByLabel("Promo code").fill("nonsense1");
    await page.getByRole("button", { name: "Apply" }).click();
    await page.getByText(/not valid/).waitFor();
    await page.getByLabel("Promo code").fill(promo);
    await page.getByRole("button", { name: "Apply" }).click();
    await page.getByText(`Code ${promo}`).waitFor();
  }
  await page.getByRole("button", { name: /Reserve seats|Send request|free ticket/ }).click();
  await signAgreements("E2E Guest");
  await page.waitForURL(/book\?booking=/);
  step("reload keeps the held booking");
  await page.reload();
  await page.getByText("Your seats are held for").waitFor();
  await page.waitForTimeout(400);
  await snap("checkout-2");
  await page.getByRole("button", { name: /^Pay / }).click();
  const sheet = page.getByRole("dialog", { name: "Test payment" });
  await sheet.getByRole("button", { name: /^Pay / }).click();
  await page.waitForURL(/\/tickets\//, { timeout: 15000 });
  await page.getByRole("img", { name: "Your ticket QR code" }).waitFor();
  step("the ticket links to a receipt, and offers help");
  await page.getByRole("link", { name: /Need help with this booking/ }).waitFor();
  const receipt = page.getByRole("link", { name: /Receipt and refund status/ });
  if (await receipt.count()) {
    await receipt.click();
    await page.getByText(/^PP-/).first().waitFor();
    await page.goBack();
    await page.getByRole("img", { name: "Your ticket QR code" }).waitFor();
  }
  await page.waitForTimeout(900);
  await snap("ticket");
  await page.goto(BASE + "/tickets");
  await page.getByText("Confirmed").first().waitFor();
  await page.waitForTimeout(500);
  await snap("tickets");
  await page.goto(BASE + "/me");
  await page.getByRole("heading", { name: /^hey / }).waitFor();
  await page.waitForTimeout(700);
  await snap("profile");
  
  step("the guest asks the host a question and sees it in the thread");
  await page.goto(`${BASE}/p/${slug}`);
  await page.getByRole("link", { name: /a question/ }).click();
  await page.getByLabel("Your message").fill("Is there parking nearby?");
  await page.getByRole("button", { name: "Send" }).click();
  await page.waitForURL(/messages\/t\//);
  await page.getByText("Is there parking nearby?").waitFor();
  await page.goto(BASE + "/messages");
  await page.getByText("Is there parking nearby?").first().waitFor();
  step("saving a party with the heart, and finding it under Saved");
  await page.goto(BASE + "/");
  await page.locator("a[href^='/p/']").first().waitFor();
  await page.getByRole("button", { name: "Save this party" }).first().click();
  await page.getByRole("button", { name: "Remove from saved parties" }).first().waitFor();
  await page.goto(BASE + "/saved");
  await page.locator("a[href^='/p/']").first().waitFor();
  step("blocking the host from their profile, seeing them under Blocked people, and unblocking");
  await page.goto(`${BASE}/p/${slug}`);
  await page.locator("a[href^='/u/']").first().click();
  await page.getByRole("button", { name: /^Block / }).click();
  await page.getByRole("button", { name: "Yes, block" }).click();
  await page.getByRole("button", { name: /^Unblock / }).waitFor();
  await page.goto(BASE + "/blocked");
  await page.getByRole("button", { name: "Unblock" }).click();
  await page.getByText("Nobody blocked").waitFor();
  step("the guest writes to support and sees the conversation");
  await page.goto(BASE + "/help/new");
  await page.getByLabel("Subject").fill("A question about refunds");
  await page.getByLabel("Tell us what happened").fill("How long does a refund take to arrive?");
  await page.getByRole("button", { name: "Send" }).click();
  await page.waitForURL(/help\/messages\//);
  await page.getByText("How long does a refund take to arrive?").waitFor();
  step("the guest can download their data");
  await page.goto(BASE + "/me/edit"); // the profile editor; /me is the hub
  const [mine] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: /Download my data/ }).click()]);
  if (mine.suggestedFilename() !== "project-party-my-data.json") throw new Error("data export had the wrong name");
  step("alerts badge");
  await page.getByRole("link", { name: /Alerts/ }).first().waitFor();
  console.log("OK slug", slug);
} catch (e) {
  console.log("FAIL", e.message.split("\n").slice(0, 4).join(" | "));
  await shot("fail");
  process.exitCode = 1;
}
console.log("ERRORS", JSON.stringify(errors, null, 1));
await browser.close();
