// Superhost: the badge on cards, the party page and the profile, the "Superhost picks" strip, and a
// host's progress card. Needs a seeded database where meera (host2) is a Superhost and aarav (host1) is
// not. Set profiles.superhost_since for meera AFTER the API starts, or the hourly job (rightly) clears it.
import { chromium } from "playwright-core";
const BASE = process.env.BASE ?? "http://localhost:5173";
const SHOTS = process.env.SHOTS;
const step = (s) => console.log("STEP", s);
const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 400, height: 860 } });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
const shot = async (name) => SHOTS && (await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true }));
try {
  step("Superhost picks on the home page lead to a party with the badge");
  await page.goto(BASE + "/");
  const picks = page.getByRole("region", { name: "Superhost picks" });
  await picks.getByRole("link").first().waitFor();
  await shot("home");
  await page.getByRole("img", { name: "Superhost" }).first().waitFor(); // on the feed cards
  await picks.getByRole("link").first().click();
  await page.getByText("Superhost", { exact: true }).first().waitFor();

  step("the badge shows on the Superhost's profile");
  await page.goto(BASE + "/u/meera");
  await page.getByRole("heading", { level: 1 }).getByText("Superhost").waitFor();

  step("a host sees each target and how far along they are");
  await page.goto(BASE + "/login");
  await page.getByLabel("Email").fill("host1@seed.example");
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(BASE + "/");
  await page.goto(BASE + "/host");
  const card = page.getByRole("region", { name: "Superhost" });
  await card.getByText("Become a Superhost").waitFor();
  if ((await card.getByRole("progressbar").count()) !== 5) throw new Error("expected five targets");
  await card.getByText(/3% commission instead of 5%/).waitFor();
  if (SHOTS) await card.screenshot({ path: `${SHOTS}/host-card.png` });
  if (errors.length) throw new Error(errors.join("\n"));
  console.log("PASS superhost checks");
} catch (e) {
  await shot("failure");
  console.error("FAIL", e);
  process.exitCode = 1;
} finally {
  await browser.close();
}
