// Adds one verified demo guest (guest@seed.example / password123) to the SCRATCH database the app runs on.
// Goes through the real register endpoint, then marks email, phone and face check as done in the scratch db
// (the only shortcut: a real sign-up needs a camera and an emailed link). Safe to run twice.
// Usage: PP_DB=/path/to/x.db node tools/seed-demo.mjs
import { spawnSync } from "node:child_process";
import { API } from "./lib/engine.mjs";

const db = process.env.PP_DB;
if (!db) throw new Error("set PP_DB to the scratch sqlite file the API uses");
const res = await fetch(`${API}/api/v1/auth/register`, {
  method: "POST", headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: "guest@seed.example", password: "password123", username: "riya_demo", full_name: "Riya Demo", dob: "1999-05-20", accepted_terms: true }),
});
if (!res.ok && res.status !== 409 && res.status !== 422) throw new Error("register failed: " + res.status + " " + (await res.text()));
const sql = `UPDATE users SET email_verified_at=datetime('now'), phone='+919000000099', phone_verified_at=datetime('now') WHERE email='guest@seed.example';
UPDATE profiles SET verification_status='verified', city='Sample City', bio='Demo guest for the reels (not a real person).' WHERE username='riya_demo';`;
const r = spawnSync("sqlite3", [db, sql], { encoding: "utf8" });
if (r.status !== 0) throw new Error(r.stderr);
// A second guest who has NOT verified yet, to show the Verify page from the start.
await fetch(`${API}/api/v1/auth/register`, { method: "POST", headers: { "content-type": "application/json" },
  body: JSON.stringify({ email: "newbie@seed.example", password: "password123", username: "new_demo", full_name: "New Demo", dob: "2000-01-15", accepted_terms: true }) });
// One sample platform offer so the offers strip has something to show (needs an admin; seed creates admin@example.com).
const login = await (await fetch(`${API}/api/v1/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email: "admin@example.com", password: "password123" }) })).json();
const now = Date.now();
const offer = await fetch(`${API}/api/v1/admin/offers`, { method: "POST", headers: { "content-type": "application/json", authorization: `Bearer ${login.access_token}` },
  body: JSON.stringify({ title: "Sample offer: 20% off tonight", subtitle: "demo data", kind: "percent", value: 20, max_discount_paise: 10000, starts_at: new Date(now - 3600e3).toISOString(), ends_at: new Date(now + 12 * 3600e3).toISOString(), flash: true, badge_text: "20% OFF" }) });
if (!offer.ok) console.warn("sample offer not created (offers API changed?): " + offer.status);
// A few host promo codes so the host Codes page is not empty (host1, one of the seed hosts).
const hostLogin = await (await fetch(`${API}/api/v1/auth/login`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email: "host1@seed.example", password: "password123" }) })).json();
for (const c of [{ code: "FIRSTPARTY", kind: "percent", value: 15, first_booking_only: true }, { code: "FRIENDS50", kind: "flat", value: 5000, max_uses: 20 }]) {
  const r = await fetch(`${API}/api/v1/host/promo-codes`, { method: "POST", headers: { "content-type": "application/json", authorization: `Bearer ${hostLogin.access_token}` }, body: JSON.stringify(c) });
  if (!r.ok) console.warn("host code not created: " + r.status + " " + (await r.text()).slice(0, 120));
}
console.log("demo guests ready: guest@seed.example (verified), newbie@seed.example (not verified), password123");
