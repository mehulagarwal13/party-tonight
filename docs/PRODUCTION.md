# Going live: what is free today and what each paid piece replaces

Everything runs locally for free. Each paid service plugs in behind one small interface, so adding it means writing
one file, not changing callers. Nothing below is built yet unless it says so.

| Today (free stand-in) | File | Real service later | What to write |
|---|---|---|---|
| `MockGateway` (payments, refunds, signed webhook) | `adapters/payments.py` | A payment provider with marketplace payouts | A class with the same four methods; point `get_gateway()` at it; keep the webhook route and the signature check |
| Console OTP sender (prints the code in the log) | `adapters/otp.py` | An SMS provider (India needs DLT registration, so start early) | A class with `send(phone, code)`; production refuses to start without one |
| Manual identity approval by an admin | `services/verification.py` | A KYC provider | Replace the admin approval with the provider's result; keep `require_verified` |
| In-app notifications only (email/SMS are log-only) | `services/notifications.py` | Email and SMS/WhatsApp providers | A worker that reads new rows and sends them |
| Files on local disk | `adapters/storage.py` | Object storage | A class with `save/read/delete/public_url` |
| SQLite file | `core/db.py` | Postgres | Change `DATABASE_URL`; the code already avoids SQLite-only features |
| In-process jobs | `workers/` | A job runner if you run several servers | The jobs are idempotent, so extra workers are safe; a shared queue is optional |

## Before real users
- **Secrets:** the app refuses to start outside dev with the default `JWT_SECRET`, `PAYMENT_WEBHOOK_SECRET` or `ID_HASH_SECRET`. Set all three, 32+ random characters (never change `ID_HASH_SECRET` later: it keys the ID-number fingerprints).
- **Trust gates:** keep `ENFORCE_TRUST_GATES=true` (the default). Only the test suite turns it off.
- **Migrations: not done.** Tables are created from the models at dev startup and never altered. Before the first real deployment add Alembic with a baseline migration (the models are already auto-imported, so `Base.metadata` is complete), and never use dev-style table creation on production data.
- **Backups: not done.** SQLite needs the database file copied regularly; Postgres needs automated backups with point-in-time recovery.
- **Rate limits** are in memory and per process. With more than one server, move them to a shared store.
- **Legal:** terms, privacy, refund policy and the host agreement are templates, not legal advice. Alcohol rules differ by state; "served alcohol" is switched off.
- **Accounts for people we ban** are blocked by profile status; fingerprinting repeat offenders is not built.
- **CI** (`.github/workflows`) has not run on GitHub yet; confirm it is green on the first pull request.

## Already in place
Security headers on every response, CORS limited to known origins, uploads checked by content and stripped of metadata,
refresh-token reuse detection, per-person and per-address rate limits on sign-in, codes and reports, an audit log of every
admin action, one-switch suspension that also ends sessions, idempotent webhooks and refunds, and database constraints
that make overselling and double refunds impossible.

## Security hardening added during the pre-launch review
- **Fails closed.** `ENVIRONMENT` defaults to `production`. Outside `dev` the app refuses to start unless `JWT_SECRET`, `PAYMENT_WEBHOOK_SECRET` and `ID_HASH_SECRET` are set (32+ characters each), trust gates and ID evidence are on, and `OTP_DEV_CODE` is empty. The dev payment endpoint, `/docs` and `/openapi.json` exist only when `ENVIRONMENT=dev`.
- **Run uvicorn behind your proxy with `--proxy-headers --forwarded-allow-ips=<proxy ip>`** so rate limits see real client addresses (otherwise every user shares the proxy's address). With more than one worker, move `core/ratelimit.py` to Redis.
- **Limits:** request bodies (256 KB JSON, 6 MB upload), images over 16 megapixels are refused before decoding, two images decode at a time. API responses are `Cache-Control: no-store`; HSTS is sent outside dev.
- **Identity:** ID photos and selfies live in private storage, are readable only by admins (each view is audited) and are deleted when the request is decided. Only a keyed one-way fingerprint of the ID number is stored (`ID_HASH_SECRET`, never rotate it). Check with a lawyer how Aadhaar numbers may be handled before launch; the app lets users pick another ID type.
- **Money safety rules added:** a payout needs a real check-in; new hosts wait 72 h and are limited to one party at a time; a changed payout account pauses payouts 7 days; suspended hosts are not paid; a cancelled party can never take a payment.
- **Known gaps (not fixed):** no email verification, and password reset sends its link through `adapters/email.py`, which only prints in dev (add a real email provider there and set `WEB_BASE_URL`); refunds made after a payout was released are not clawed back; registration reveals whether an email exists; check-in is scanned by the host, so a determined host with many verified accomplices who each buy a ticket is slowed (10% fees, 72 h hold, reports) but not stopped, and only a paid ID service and bank-name match close it.


## Added in the production pass
- **Migrations:** Alembic (`api/alembic`), tested on SQLite and Postgres; `alembic upgrade head` runs before every start. Dev still creates tables from the models; production never does.
- **Postgres:** the whole suite passes on it (`TEST_DATABASE_URL=postgresql+asyncpg://...`), and CI runs it.
- **Logging:** JSON lines with request ids and an access log (no bodies or query strings).
- **Paying hosts:** payouts move released -> paid with the bank reference (CSV export for the transfer, audited). Hosts see their payout history.
- **Email:** outbox with retries and a real SMTP sender (`SMTP_HOST`); email confirmation; booking, reminder and payout emails for confirmed addresses; password reset goes through it. Without `SMTP_HOST` outside dev, mail waits in the outbox.
- **Deploy and backups:** `docs/DEPLOY.md`, `deploy/` (systemd, nginx with CSP, backup script, env template).
- **Payments:** `RazorpayGateway` (orders, signed webhooks, refunds that cannot double-refund) with Razorpay's hosted checkout in the web app; production refuses to start with the test gateway. Needs a test-mode run against Razorpay before live keys (see DEPLOY.md).
- **Still open:** paid ID verification, GST on fees, legal pages, SMS provider for phone codes (still the dev console), Redis for rate limits if you run more than one API process.

## Product features added in the second pass
- **Messaging:** guest-host threads per party (`/messages`), private to the two people, ordered by an atomic per-thread sequence. Phone numbers, emails and links are blocked until the guest has a confirmed booking; 20 messages a minute, 15 new threads a day, 500 per thread; one alert per burst of messages. Reporting a person works from their profile.
- **Door links:** a host makes a link for a friend (`/door/<secret>`) that checks guests in to one live party, with no account; only a hash is stored, it expires 2 hours after the party, the host can switch it off, at most 5 at once.
- **Reputation:** public reviews on profiles and party pages (first name and photo of the author only); hosts see each guest's track record (parties attended, not checked in, rating, verified) when deciding on requests.
- **Host again:** copies a party into a new draft (details, tickets, address, photos; no dates, no sales).
- **About page** carries all the explanation (how it works, safety, FAQ) so the home page goes straight to the parties.
- **Saved parties:** heart on cards and the party page, a Saved page, and one "filling up" alert per person for a saved party starting within 48 h with 5 or fewer seats.
- **Admin overview:** takings, revenue, refunds, growth, payout position, daily chart, top hosts and parties, and the queues waiting for the team (`GET /admin/metrics`).
- **Phone alerts (web push):** optional, off until VAPID keys are set; queued with retries; dead devices are removed (see DEPLOY.md 4b).
- **Hindi:** English/हिन्दी switch in the header (remembered; Hindi browsers start in Hindi). Covered: navigation, home and filters, party cards and page, checkout, tickets and ticket page, sign in and sign up, saved, messages, alerts, profile basics. Dictionaries are `web/src/i18n/en.ts` and `hi.ts`; the build fails if a Hindi text is missing or has different blanks. **Not translated:** host tools, admin, the About and legal pages, and error messages that come from the server. **Have a native Hindi speaker read `hi.ts` before launch** (I wrote it in plain everyday Hindi, but it has not been reviewed).
- **Link previews:** shared party links show the party's title, picture, time, area and price in chats (`/api/v1/og/p/{slug}`, nginx sends crawlers there; nothing private).
- **Host insights:** views, saves, questions, bookings, conversion and plain suggestions for each live party.
- **Blocking:** anyone can block anyone (not admins) from a profile; hosts can block from the guest list. Both directions: no bookings or waitlist, no messages, no parties in each other's feed. Pending requests and waitlist spots between the two end; paid bookings are never cancelled by a block. The other person is not told and gets a neutral "not available" answer. Manage under Profile > Blocked people.
## Third pass: guest, host and operations features
- **Search:** free text (title, description, area, vibe, host name), a day picker and "near me". Near-me uses a point the host saves from the venue; guests only ever get whole kilometres, never coordinates. nginx must allow `geolocation=(self)`.
- **Discount codes, wallet credit, referrals:** a discount is taken off the ticket price *before* the booking is stored, so fees, refunds and payouts need no special case. Host codes are paid by the host; admin ("platform") codes are paid by us and topped up to the host at payout. A code is claimed with one conditional UPDATE (one use per guest is also a database index), and handed back when a booking dies unpaid. Wallet credit pays up to half a ticket and is restored if the host or an admin cancels, or the booking expires. Referral rewards are paid by a job once the invited person has attended a *finished* party with a paid ticket (min Rs 200), never when the host is one of the two, at most 10 per inviter. Credit has no cash value and ends with the account.
- **Ticket transfer:** once, until 2 hours before the start, to a verified person who could have booked it. The old QR code stops working at once (the token carries a version); a ticket given away cannot be cancelled for a refund (it would go to the payer). Names for the other seats are shown to the host and at the door.
- **Follow hosts, photos from the night, receipts:** followers are alerted once per new party (worker); finished-party photos can be added by people who were checked in (and the host) for 14 days, removed by the author, host or an admin; a receipt shows the charge, discount, fee, payment reference and every refund with where it is. It is a payment receipt, not a tax invoice, until GST registration (`INVOICE_GSTIN`).
- **Host tools:** repeat a party weekly/fortnightly/four-weekly as linked drafts (each still reviewed on its own), early-bird deadline per ticket type, door team (up to 3 co-hosts who see the guest list and check people in, nothing else), updates to all ticket holders (3 a day), guest-list CSV (formulas defanged), earnings statement and CSV by Indian financial year, and a first-booking checklist.
- **Operations:** chargebacks arrive on the signed webhook (or are logged by hand), hold the party's payout while open, and are tracked to won/lost/closed. In-app help desk (people write from a booking; admins reply, replies alert the person) and a help centre. Feature switches (`referrals`, `transfers`, `memories`, `announcements`, `co_hosts`) with stable percentage rollouts, enforced on the server. A signup-to-attendance funnel counted from real data (no tracking script). Listing search and bulk approve/reject.
- **Privacy and search engines:** "download my data" (own data only), grievance officer page (fill in the placeholders before launch), sitemap.xml and robots.txt from live parties, schema.org Event data on shared links (area only).
- **Checks added:** accessibility scan (axe-core, light and dark, `e2e/a11y-checks.mjs`) is clean on the public screens; a load test (`python -m app.scripts.loadtest`) showed about 330 requests/s with 60 visitors, p95 under 70 ms on SQLite.
- **Honest gaps:** Hindi covers the guest journey only (not the new screens, host tools or admin); no store app yet (PWA only); chargeback evidence is sent in the Razorpay dashboard; clawing back a payout already paid for a lost chargeback is a manual step; branch protection and required CI checks must be set on GitHub by the repo owner.
## Fourth pass: face verification and email
- **Face check instead of an ID number** (`VERIFICATION_METHOD=face`, the default). A person adds a profile picture of their face, then takes three live photos with the camera (straight, then a head turn each way; nothing can be uploaded from the gallery). The server checks each photo has exactly one clear face, that the head really turns, that all three are the same person and that the straight one matches the profile picture. A clear match verifies at once; a doubtful match, or a face that looks like another account, goes to an admin who sees the selfie beside the profile picture; a clear mismatch asks them to try again (5 tries a day, each challenge works once for 5 minutes). Photos are analysed in memory and deleted; no ID number is collected.
- **The engine** is OpenCV's YuNet (finds the face) and SFace (a 128-number signature): small, free, Apache-licensed, run on our own server. Download once per server with `python -m app.scripts.get_face_models` (checksummed). On real photos the same person scored 0.80 to 0.91 and a different person 0.13 (clear match from 0.45, admin review from 0.28; tune `FACE_PASS`, `FACE_REVIEW`). With `FACE_BACKEND=off` or missing models, every request goes to an admin and the app still works. `FACE_BACKEND=fake` (accepts anything) is refused outside dev.
- **What it does not prove, plainly:** a live person is behind the profile picture, nothing more. **Age is self-declared** (the date of birth typed at sign-up); an ID used to back it for the 21 and 25 parties. Liveness is basic: it stops a held-up photo, not a determined person with a video of the victim. The head-turn thresholds (`STRAIGHT_MAX` 0.22, `TURN_MIN` 0.30 in `services/face_verify.py`) were set from landmark geometry and need tuning on real phones; a better anti-spoof model is a later step.
- **Biometric data:** the only thing kept is a numeric face signature of a VERIFIED person, to catch one person opening several accounts or a banned person returning. It is wiped on rejection and when the account is deleted, the sign-up flow asks for explicit consent, and the privacy page should say so. Have a lawyer confirm this suits India's DPDP Act before launch.
- **Email through Gmail SMTP** (`docs/GMAIL-SMTP.md`): sign-up sends a confirmation link; booking and hosting now need a **confirmed email** as well as face and phone (`REQUIRE_EMAIL_VERIFICATION`). `python -m app.scripts.send_test_email you@gmail.com` checks the settings and explains failures in plain words. Port 587 (STARTTLS) and 465 both work; messages carry Date and Message-ID headers.
- **Not built:** SMS provider for phone codes (still the dev console).
