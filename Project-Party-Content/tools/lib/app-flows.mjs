// Scripted tours of the REAL app, shown inside the phone on the stage (390x844, scaled up).
// Each flow = { as: role, path: start page, run(ctx, seconds) }. run() should take about `seconds`.
// If a screen changes, fix the locator here and re-run: node tools/record.mjs --day N --app
import { API, WEB, sleep } from "./engine.mjs";

const LOGINS = { guest: "guest@seed.example", newbie: "newbie@seed.example", host: "host1@seed.example", admin: "admin@example.com" };
const tokenCache = {};

async function tokens(role) {
  if (tokenCache[role]) return tokenCache[role];
  const r = await fetch(`${API}/api/v1/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email: LOGINS[role], password: "password123" }) });
  if (!r.ok) throw new Error(`cannot sign in as ${role}: ${r.status}. Is the app running (tools/start-app.sh)?`);
  return (tokenCache[role] = await r.json());
}

/** Everything a flow needs, bound to the stage page's iframe. */
export function makeCtx(page) {
  const frame = () => page.frames().find((f) => f.name() === "app" || f.url().startsWith(WEB));
  const ctx = {
    page, sleep,
    get frame() { return frame(); },
    /** Load the app, sign in as `role` (or sign out), go to `path`. Invisible while the phone is hidden. */
    async prepare(role, path) {
      await page.evaluate((u) => window.openApp(u), WEB + "/about");
      const f = frame();
      await f.waitForLoadState("networkidle").catch(() => {});
      const t = role ? await tokens(role) : null;
      await f.evaluate((t) => { t ? localStorage.setItem("pp.tokens", JSON.stringify({ access_token: t.access_token, refresh_token: t.refresh_token })) : localStorage.removeItem("pp.tokens"); localStorage.setItem("theme", "light"); }, t);
      await ctx.goto(path);
    },
    async goto(path) {
      await frame().goto(WEB + path);
      await frame().waitForLoadState("networkidle").catch(() => {});
      await frame().evaluate(() => { const s = document.createElement("style"); s.textContent = "@keyframes tap{0%{transform:scale(.4);opacity:1}100%{transform:scale(1.8);opacity:0}}.tap{position:fixed;z-index:99999;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;background:rgba(167,139,250,.55);border:3px solid #fff;pointer-events:none;animation:tap .7s ease-out both}"; document.head.append(s); });
      await sleep(700);
    },
    /** Tap an element: ripple, then click. `loc` is a Playwright locator in the frame. */
    async tap(loc) {
      const el = loc.first();
      await el.scrollIntoViewIfNeeded();
      const box = await el.boundingBox();
      if (box) await frame().evaluate(([x, y]) => { const d = document.createElement("div"); d.className = "tap"; d.style.left = x + "px"; d.style.top = y + "px"; document.body.append(d); setTimeout(() => d.remove(), 800); }, [box.x + box.width / 2, box.y + box.height / 2]);
      await sleep(250);
      const before = frame().url();
      await el.click();
      await sleep(900);
      if (frame().url() !== before) { await frame().waitForLoadState("networkidle").catch(() => {}); await frame().evaluate(() => window.scrollTo(0, 0)); await sleep(700); }
    },
    /** Smooth scroll of the page by `px` over `ms` (eased, like a thumb). */
    async scroll(px, ms = 1800) {
      await frame().evaluate(([px, ms]) => new Promise((res) => {
        const y0 = window.scrollY, t0 = performance.now();
        const step = (t) => { const k = Math.min(1, (t - t0) / ms); window.scrollTo(0, y0 + px * (k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2)); k < 1 ? requestAnimationFrame(step) : res(); };
        requestAnimationFrame(step);
      }), [px, ms]);
    },
    /** The n-th distinct party link on the current page (the feed also shows parties in a strip). */
    async partyHref(n = 0) {
      const hrefs = await frame().locator("a[href^='/p/']").evaluateAll((a) => [...new Set(a.map((x) => x.getAttribute("href")))]);
      return hrefs[n];
    },
    /** Sign the e-sign sheet like a person: read to the end, tick the boxes, pick the first option, type the name, sign. */
    /** Go to the first party (after the first `skip`) that can be booked; call it on the feed. */
    async bookable(skip = 0) {
      const hrefs = await frame().locator("a[href^='/p/']").evaluateAll((a) => [...new Set(a.map((x) => x.getAttribute("href")))]);
      for (const h of hrefs.slice(skip)) {
        await ctx.goto(h);
        if (await frame().locator('button[aria-label="swipe to join"]:visible, a[href$="/book"]:visible').count()) return;
      }
    },
    async sign(name = "Riya Demo") {
      const f = frame();
      const btn = f.getByRole("button", { name: "I agree and sign" });
      await btn.waitFor({ state: "visible", timeout: 8000 });
      const dialog = f.getByRole("dialog").filter({ has: btn });
      await sleep(900);
      await dialog.locator("div.overflow-y-auto").evaluate((el) => new Promise((res) => {
        const y0 = el.scrollTop, y1 = el.scrollHeight, t0 = performance.now();
        const step = (t) => { const k = Math.min(1, (t - t0) / 2200); el.scrollTop = y0 + (y1 - y0) * k; k < 1 ? requestAnimationFrame(step) : res(); };
        requestAnimationFrame(step);
      }));
      await sleep(400);
      for (const box of await dialog.locator('input[type="checkbox"]').all()) { await box.check(); await sleep(350); }
      for (const g of await dialog.getByRole("radiogroup").all()) { await g.locator('input[type="radio"]').first().check(); await sleep(350); }
      await dialog.getByLabel("Type your full name to sign").pressSequentially(name, { delay: 90 });
      for (let i = 0; i < 3 && (await btn.isDisabled()); i++) { // filling the form can move the sheet off its end
        await dialog.locator("div.overflow-y-auto").evaluate((el) => { el.scrollTop = el.scrollHeight; });
        await sleep(500);
      }
      await sleep(400);
      await btn.click();
      await btn.waitFor({ state: "hidden", timeout: 10000 });
      await sleep(900);
    },
    byText: (t) => frame().getByText(t, { exact: false }),
    role: (r, name) => frame().getByRole(r, { name }),
  };
  return ctx;
}

const fill = async (ctx, ms, started) => { const left = ms - (Date.now() - started); if (left > 0) await sleep(left); };
/** Run `steps` and then wait so the whole thing lasts `seconds`. */
const timed = (steps) => async (ctx, seconds) => { const t = Date.now(); try { await steps(ctx); } catch (e) { console.warn("  (flow step skipped: " + String(e.message).split("\n")[0] + ")"); } await fill(ctx, seconds * 1000, t); };

const firstParty = (ctx) => ctx.frame.locator("a[href^='/p/']").first();

export const FLOWS = {
  // The signed-out feed: scroll, open a filter.
  feed: { as: null, path: "/", run: timed(async (c) => {
    await c.sleep(600); await c.scroll(430, 1500); await c.scroll(-430, 900);
    await c.tap(c.role("button", /chill|vibe/i)); await c.sleep(1500);
  }) },
  feedScroll: { as: null, path: "/", run: timed(async (c) => { await c.scroll(700, 2200); await c.sleep(500); await c.scroll(700, 2200); }) },
  // Open a party and read it.
  party: { as: null, path: "/", run: timed(async (c) => {
    await c.tap(firstParty(c)); await c.sleep(600); await c.scroll(520, 1800); await c.scroll(520, 1800);
  }) },
  // The booking screen: choose a ticket, add a seat, see the fee.
  checkout: { as: "guest", path: "/", run: timed(async (c) => {
    await c.goto(await c.partyHref(0)); await c.sleep(500); await c.scroll(300, 1000); await c.scroll(-300, 600);
    await c.tap(c.frame.locator('a[href$="/book"]:visible, button[aria-label="swipe to join"]:visible')); await c.sleep(800);
    await c.tap(c.role("button", "+")); await c.sleep(400);
  }) },
  // Continue on the booking screen: scroll to the price breakdown (offer line, fee, total).
  checkoutMore: { as: "guest", path: "/", run: timed(async (c) => { await c.scroll(260, 1400); await c.sleep(800); }) },
  // Reserve the seats: the e-sign sheet opens, sign it, the booking is held for 10 minutes.
  reserve: { as: "guest", path: "/", run: timed(async (c) => {
    await c.tap(c.role("button", /Reserve seats|Send request|free ticket/));
    await c.sign("Riya Demo");
    await c.page.waitForTimeout(200); await c.frame.getByText("Your seats are held for").waitFor({ timeout: 8000 }); await c.sleep(1200);
  }) },
  // Pay with the test gateway and open the QR ticket.
  payTicket: { as: "guest", path: "/", run: timed(async (c) => {
    await c.tap(c.role("button", /^Pay /)); const sheet = c.frame.getByRole("dialog", { name: "Test payment" });
    await c.sleep(900); await c.tap(sheet.getByRole("button", { name: /^Pay / }));
    await c.frame.getByRole("img", { name: "Your ticket QR code" }).waitFor({ timeout: 15000 }); await c.sleep(1200);
  }) },
  // Day 17: book another party and sign its consent, then see the signed copy under My agreements.
  consent: { as: "guest", path: "/", run: timed(async (c) => {
    await c.bookable(1); await c.sleep(500);
    await c.tap(c.frame.locator('a[href$="/book"]:visible, button[aria-label="swipe to join"]:visible')); await c.sleep(700);
    await c.tap(c.role("button", /Reserve seats|Send request|free ticket/));
    await c.sign("Riya Demo");
  }) },
  // The "Verify your account" page.
  verify: { as: "newbie", path: "/verify", run: timed(async (c) => { await c.sleep(900); await c.scroll(420, 2400); await c.sleep(600); }) },
  // A party page scrolled down to its cancellation policy.
  partyPolicy: { as: null, path: "/", run: timed(async (c) => {
    await c.tap(firstParty(c)); await c.sleep(500);
    await c.scroll(700, 1600);
    await c.frame.getByRole("heading", { name: /Cancellation/ }).evaluate((el) => el.scrollIntoView({ behavior: "smooth", block: "center" }));
    await c.sleep(2600);
  }) },
  // Host dashboard, then earnings.
  hostDash: { as: "host", path: "/host", run: timed(async (c) => {
    await c.sleep(1500); await c.scroll(620, 2600); await c.sleep(500); await c.scroll(620, 2600);
  }) },
  earnings: { as: "host", path: "/host", run: timed(async (c) => {
    await c.goto("/host/earnings"); await c.sleep(500); await c.scroll(480, 2200); await c.sleep(500);
  }) },
  codes: { as: "host", path: "/host", run: timed(async (c) => { await c.goto("/host/codes"); await c.sleep(900); await c.scroll(420, 2200); await c.sleep(500); }) },
  // One party's room: guests and the door scanner.
  partyRoom: { as: "host", path: "/host", run: timed(async (c) => {
    await c.scroll(430, 1400); const l = c.frame.locator("a[href^='/host/p/']").first(); await c.tap(l); await c.sleep(700); await c.scroll(450, 1800);
  }) },
  // The admin console, tab by tab (names are the console's real tab names).
  admin: { as: "admin", path: "/admin", run: (tabs) => timed(async (c) => {
    await c.sleep(700);
    for (const t of tabs) { await c.tap(c.role("button", new RegExp("^" + t + "$"))); await c.sleep(1600); await c.scroll(300, 900); await c.scroll(-300, 400); }
  }) },
  // The look of the app: dark mode, Hindi, bottom bar.
  looks: { as: null, path: "/", run: timed(async (c) => {
    await c.sleep(600); await c.scroll(300, 1200); await c.scroll(-300, 600);
    await c.tap(c.role("button", /^Dark$/)); await c.sleep(2200);
    await c.scroll(300, 1200); await c.scroll(-300, 600);
    await c.tap(c.role("button", /^Language:/)); await c.sleep(2400);
  }) },
  bottomBar: { as: "host", path: "/", run: timed(async (c) => {
    for (const n of ["Tickets", "Host", "Alerts", "Profile", "Home"]) { await c.tap(c.frame.getByRole("navigation", { name: "Main" }).getByText(n, { exact: true })); await c.sleep(700); }
  }) },
  // Features built by other workstreams: check these routes and texts once the features are final.
  offersFeed: { as: "guest", path: "/", run: timed(async (c) => {
    await c.sleep(600); await c.scroll(400, 1600);
    const o = c.frame.locator("a[href^='/offers/']").first();
    if (await o.count()) { await c.tap(o); await c.sleep(600); await c.scroll(300, 1400); }
  }) },
  leaderboard: { as: "guest", path: "/leaderboard", run: timed(async (c) => { await c.sleep(2600); await c.scroll(480, 2600); await c.sleep(900); await c.scroll(480, 2200); }) },
  hub: { as: "guest", path: "/me", run: timed(async (c) => { await c.sleep(1800); await c.scroll(620, 2600); await c.sleep(600); await c.scroll(620, 2600); }) },
  agreements: { as: "guest", path: "/me/agreements", run: timed(async (c) => { await c.goto("/me/agreements"); await c.sleep(700); await c.scroll(250, 1500); }) },
  // Tickets page (empty or with bookings), saved parties.
  saved: { as: "guest", path: "/", run: timed(async (c) => { await c.tap(c.role("link", /saved/i)); await c.sleep(1200); }) },
};

/** A flow by name; the admin flow takes the list of tab names after a colon: "admin:Payouts,Payments,Fees". */
export function getFlow(name) {
  if (name.startsWith("admin:")) return { ...FLOWS.admin, run: FLOWS.admin.run(name.slice(6).split(",")) };
  const f = FLOWS[name];
  if (!f) throw new Error("unknown flow " + name);
  return f;
}
