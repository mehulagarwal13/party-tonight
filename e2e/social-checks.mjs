// WhatsApp alerts and sharing, friends going, city seasons. Needs the API with WHATSAPP_BACKEND=fake
// and the data from a seeded database where host1 and host2 follow each other and host2 has a ticket.
import { chromium } from "playwright-core";
const BASE = process.env.BASE ?? "http://localhost:5173";
const SLUG = process.env.SLUG;
const SHOTS = process.env.SHOTS;
const step = (s) => console.log("STEP", s);
const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 400, height: 860 } });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
// The switches are saved, then shown: click and wait for the new state rather than check().
const flip = async (box, on) => {
  if ((await box.isChecked()) !== on) await box.click();
  await page.waitForFunction(([el, want]) => el.checked === want, [await box.elementHandle(), on]);
};
const shot = async (name) => SHOTS && (await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true }));
try {
  await page.goto(BASE + "/login");
  await page.getByLabel("Email").fill("host1@seed.example");
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(BASE + "/");

  step("a friend going shows on the party page, with a WhatsApp share");
  await page.goto(`${BASE}/p/${SLUG}`);
  await page.getByRole("region", { name: "Friends going" }).getByText(/is going/).waitFor();
  const wa = await page.getByRole("link", { name: "Share on WhatsApp" }).getAttribute("href");
  if (!wa?.startsWith("https://wa.me/?text=")) throw new Error("no WhatsApp share link: " + wa);
  await shot("friends-going");

  step("the city season card shows prizes and last month's winners");
  await page.goto(BASE + "/leaderboard");
  const season = page.getByRole("region", { name: "Delhi season" });
  await season.getByText("₹500").waitFor();
  await season.getByText("@meera").waitFor();
  await season.getByRole("button", { name: /see the Delhi board/ }).click();
  await season.screenshot({ path: SHOTS ? `${SHOTS}/season.png` : "/dev/null" });

  step("WhatsApp alerts switch on, friends sharing switches off and back");
  await page.goto(BASE + "/me/edit");
  await flip(page.getByRole("checkbox", { name: /WhatsApp alerts/ }), true);
  await page.waitForTimeout(500);
  await page.reload();
  if (!(await page.getByRole("checkbox", { name: /WhatsApp alerts/ }).isChecked())) throw new Error("WhatsApp did not stay on");
  await flip(page.getByRole("checkbox", { name: /Friends see where/ }), false);
  await page.waitForTimeout(500);
  await page.reload();
  if (await page.getByRole("checkbox", { name: /Friends see where/ }).isChecked()) throw new Error("sharing did not stay off");
  await flip(page.getByRole("checkbox", { name: /Friends see where/ }), true);
  await page.getByRole("region", { name: "Alerts and sharing" }).screenshot({ path: SHOTS ? `${SHOTS}/alerts.png` : "/dev/null" });

  step("anyone can be followed from their profile");
  await page.goto(BASE + "/u/meera");
  await page.getByRole("button", { name: "Following" }).waitFor();
  console.log("OK");
} catch (e) {
  console.error("FAIL", e);
  await shot("social-fail");
  process.exitCode = 1;
}
console.log("ERRORS", JSON.stringify(errors));
await browser.close();
