// A host cannot skip required information while creating a listing: every step stops them, says what
// is missing, and later steps stay closed until the earlier ones are filled in.
import { chromium } from "playwright-core";

const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const BASE = process.env.BASE ?? "http://localhost:5173";
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const page = await (await browser.newContext({ viewport: { width: 390, height: 844 } })).newPage();
const step = (s) => console.log("STEP", s);
const stepNo = () => new URL(page.url()).searchParams.get("step") ?? "1";
const local = (days, hour) => { const d = new Date(Date.now() + days * 86400000); d.setHours(hour, 0, 0, 0); const p = (n) => String(n).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:00`; };
const next = () => page.getByRole("button", { name: "Save and continue" }).click();
const alertText = async () => (await page.getByRole("alert").filter({ hasText: "You cannot continue yet" }).textContent()) ?? "";
let failed = false;

try {
  await page.goto(BASE + "/login");
  await page.getByLabel("Email").fill("host8@seed.example");
  await page.getByLabel("Password", { exact: true }).fill("password123");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(BASE + "/");

  step("1 Basics: Continue with nothing filled in shows what is required and stays put");
  await page.goto(BASE + "/host/new");
  await next();
  await page.getByText("Give your party a name").waitFor();
  await page.getByText("Choose a party type").waitFor();
  await page.getByText("Choose a start time").waitFor();
  await page.getByText("Choose an end time").waitFor();
  if (stepNo() !== "1" || page.url().includes("/edit")) throw new Error("it moved on with the basics empty");

  step("1 Basics: an end before the start is refused");
  await page.getByLabel("Party name").fill("Rooftop listening night");
  await page.getByLabel("Party type").selectOption({ index: 1 });
  await page.getByLabel("Starts").fill(local(5, 20));
  await page.getByLabel("Ends").fill(local(5, 18));
  await next();
  await page.getByText("The end must be after the start").waitFor();
  await page.getByLabel("Ends").fill(local(5, 23));
  await next();
  await page.waitForURL(/step=2/);

  step("2 Vibe: Continue empty is refused with an alert listing vibes, description and photos");
  await next();
  await page.getByRole("alert").filter({ hasText: "You cannot continue yet" }).waitFor();
  const a = await alertText();
  for (const word of ["Vibes", "Description", "Photos"]) if (!a.includes(word)) throw new Error(`the alert does not mention ${word}: ${a}`);
  if (stepNo() !== "2") throw new Error("it moved on with the vibe step empty");
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/listing-blocked.png` });

  step("a later step cannot be opened by typing its address");
  const here = page.url();
  await page.goto(here.replace("step=2", "step=6"));
  await page.getByText("Please finish this step first").waitFor();
  await page.getByText("Step 2 of 6").waitFor();

  step("2 Vibe: filling vibes and description still is not enough without a photo");
  await page.getByRole("button", { name: "chill", exact: true }).click();
  await page.getByLabel("What should guests expect?").fill("A relaxed rooftop evening with vinyl records, good tea and people who like to talk. ".repeat(2));
  await next();
  await page.getByRole("alert").filter({ hasText: "You cannot continue yet" }).waitFor();
  const b = await alertText();
  if (!b.includes("Photos") || b.includes("Vibes") || b.includes("Description")) throw new Error("only the photo should be missing now: " + b);
  await page.locator("input[type=file]").setInputFiles({ name: "room.png", mimeType: "image/png", buffer: PNG });
  await page.getByText("(1/8)").waitFor();
  await next();
  await page.waitForURL(/step=3/);

  step("3 Place: venue, area and address are all required");
  await next();
  await page.getByText("Choose a venue type").waitFor();
  await page.getByText("Enter the area").waitFor();
  await page.getByText("Enter the full address").waitFor();
  await page.getByLabel("Venue type").selectOption({ index: 1 });
  await page.getByLabel("Area (shown publicly)").fill("Hauz Khas, South Delhi");
  await page.getByLabel("Full address").fill("12 Example Lane, Hauz Khas");
  await next();
  await page.waitForURL(/step=4/);

  step("4 Guests and tickets: at least one ticket type is required");
  await page.getByLabel("How many guests?").fill("20");
  await next();
  await page.getByRole("alert").filter({ hasText: "You cannot continue yet" }).waitFor();
  if (!(await alertText()).includes("Tickets")) throw new Error("the alert should ask for a ticket type");
  await page.getByLabel("Ticket name").fill("General");
  await page.getByLabel(/^Price/).fill("0");
  await page.getByLabel("Seats").fill("20");
  await page.getByRole("button", { name: "Add ticket type" }).click();
  await page.getByText("General").first().waitFor();
  await next();
  await page.waitForURL(/step=5/);

  step("5 and 6: with everything filled in, the rest opens");
  await next();
  await page.waitForURL(/step=6/);
  await page.getByText("Before you submit").waitFor();
  console.log("OK");
} catch (e) {
  console.log("FAIL", e.message.split("\n").slice(0, 3).join(" | "));
  await page.screenshot({ path: "shot-listing-fail.png", fullPage: true });
  failed = true;
}
await browser.close();
process.exitCode = failed ? 1 : 0;
