# Deploying Project Party (no Docker)

One small Linux server (Ubuntu 22.04+, 2 GB RAM is plenty to start) runs Postgres, the API and nginx. Everything below is a file in `deploy/`.

## 1. Before you start
- A domain name pointing at the server, and a TLS certificate (`certbot --nginx`).
- Read `docs/PRODUCTION.md` (what is real, what is a stand-in) and `docs/TRUST-AND-FRAUD.md`.
- **Money:** the test payment gateway works only with `ENVIRONMENT=dev`; production uses Razorpay (see "Before real money" below).

## 2. Server setup
```bash
sudo apt install -y postgresql nginx python3.12-venv sqlite3 nodejs npm
sudo useradd --system --create-home projectparty
sudo -u postgres createuser projectparty --pwprompt
sudo -u postgres createdb -O projectparty projectparty
```
Put the code in `/srv/project-party` (git clone). Then:
```bash
cd /srv/project-party/api && python3 -m venv .venv && .venv/bin/pip install -e .
cd ../web && npm ci && VITE_API_URL= npm run build        # empty VITE_API_URL: same origin
sudo mkdir -p /etc/project-party /srv/project-party/uploads && sudo chown projectparty /srv/project-party/uploads
```

## 3. Configure
`sudo cp deploy/env.production.example /etc/project-party/api.env`, fill it in, `chmod 600` it. The API **refuses to start** unless the two secrets (`JWT_SECRET`, `PAYMENT_WEBHOOK_SECRET`) are 32+ characters, trust gates are on, the face engine is a real one, and `WEB_BASE_URL` is a real address.

## 3b. Face check models and email
- **Face models (once per server):** `cd api && .venv/bin/python -m app.scripts.get_face_models` downloads two small free models (about 38 MB, Apache-2.0, checksummed) to `api/models/face`. Without them every verification waits for an admin (the app still works). Keep `FACE_BACKEND=opencv`; `fake` is refused in production.
- **Email:** see `docs/GMAIL-SMTP.md`. Booking and hosting need a confirmed email, so set up SMTP *before* launch and run `python -m app.scripts.send_test_email you@gmail.com`.

## 4. Run
```bash
sudo cp deploy/project-party-api.service deploy/project-party-worker.service /etc/systemd/system/
sudo cp deploy/nginx.conf.example /etc/nginx/sites-available/project-party   # edit the domain
sudo ln -s /etc/nginx/sites-available/project-party /etc/nginx/sites-enabled/ && sudo nginx -t && sudo systemctl reload nginx
sudo systemctl enable --now project-party-api project-party-worker
curl -fsS https://app.example.com/ready          # {"status":"ready"}
```
There are **two services**: the API answers web requests; the **worker** (`python -m app.workers`) runs the background jobs (emails, payouts, reminders, alerts, expiring holds). The API unit sets `RUN_JOBS=false`, so never put `RUN_JOBS` in the env file. If the worker stops nothing is lost (every job catches up), and the admin **Health** tab shows each job as "stopped" or "failing" with its last error.

**To update the server:** `cd /srv/project-party && deploy/deploy.sh`. It pulls `main` (fast-forward only), installs the locked dependencies (`api/requirements.lock`, hash-checked), fetches the face models, builds the web app, runs the migrations, restarts both services and waits for `/ready`. If the new version does not become ready it stops and tells you how to go back. See `docs/OPERATIONS.md` for what to check and what to do when something breaks.

First admin: register normally in the app, then `cd api && .venv/bin/python -m app.scripts.make_admin you@example.com` (with the same env loaded: `set -a; . /etc/project-party/api.env; set +a`).

## 4b. Phone alerts (optional)
`cd api && .venv/bin/python -m app.scripts.vapid` prints `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY`: put both in `/etc/project-party/api.env` (and `VAPID_SUBJECT=mailto:you@yourdomain`), restart. Alerts then appear in Alerts > "Alerts on this device". Needs https (browsers refuse push on plain http); on an iPhone the app must be added to the home screen first. Never change the pair later: every phone would have to sign up again. Alerts are sent only for time-sensitive events (approvals, seats opening, messages, reminders, payouts) and a dead phone is forgotten automatically. The push code is tested with a fake push service; open the site on a real phone and send yourself a booking approval to see one arrive.

## 4c. Link previews
Party links shared on WhatsApp, Instagram or Telegram show the party's picture, title, time, area and price. The nginx example sends link-preview crawlers to `/api/v1/og/p/<slug>` (only public details; never the address). Check it with `curl -A WhatsApp https://app.example.com/p/<slug>`: you should see the `og:` tags, and a normal browser still gets the app.

## 4d. Search engines, chargebacks, receipts
- **Sitemap and robots:** nginx serves `/sitemap.xml` and `/robots.txt` from the API (`/api/v1/seo/...`), built from the live parties. Submit `https://app.example.com/sitemap.xml` in Google Search Console. Shared party pages also carry schema.org Event data (area only, never the address).
- **Location:** the nginx `Permissions-Policy` must say `geolocation=(self)` (the example does). "Near me" and the host's "use my location" button stop working without it.
- **Chargebacks:** in the Razorpay dashboard, add these events to the webhook you already created for payments: `payment.dispute.created`, `.under_review`, `.action_required`, `.won`, `.lost`, `.closed`. While a chargeback is open the party's payout waits; the admin sees it under Chargebacks. Send evidence in the Razorpay dashboard.
- **Receipts:** set `INVOICE_LEGAL_NAME` and, once registered for GST, `INVOICE_GSTIN` in the env file; set `SUPPORT_EMAIL` to the inbox a person can write to. Receipts are payment receipts until a tax invoice flow is agreed with your accountant.
- **Referral rewards:** `REFERRAL_REWARD_PAISE` (0 turns them off), `REFERRAL_MIN_TICKET_PAISE`, `REFERRAL_MAX_REWARDS`. The admin Switches tab can also turn features off in a minute.

## 4e. Speed: what nginx does for you
The example config (`deploy/nginx.conf.example`) already does four things, all free: it serves **photos straight from disk** (`/media/` is an `alias` to `uploads/public`, so Python never touches an image; the private selfie folder is a different directory and unreachable), **compresses** JSON and scripts, **caps one visitor at 30 API calls a second** (shared by every API process), and keeps a **5-second copy of the signed-out home feed** (signed-in people send an Authorization header and skip it). Payment webhooks are excluded from the cap and the cache. These nginx settings were written to the standard docs but **not run here** (no nginx on the build machine): run `sudo nginx -t` before reloading, and check `curl -sI https://app.example.com/api/v1/parties` shows `X-Cache: MISS` then `HIT`.

## 5. Backups (do this on day one)
`crontab -e` as `projectparty`: `17 3 * * * DATABASE_URL=... /srv/project-party/deploy/backup.sh` (see the script). Copy the backup folder off the server too, and **test a restore** once:
`pg_restore --clean --dbname projectparty db-XXXX.dump`, and untar the uploads.

## 6. Changing the database later
Change a model, then `alembic revision --autogenerate -m "what changed"` and **read the file it writes**. Alembic cannot see a new value added to an enum: add it by hand (copy `alembic/versions/0002_*`). `pytest tests/test_migrations.py` fails if you forget. Never edit a migration that has been deployed; add a new one.

## 7. Watching it
Logs are one JSON object per line with a `request_id` (`journalctl -u project-party-api -o cat | jq`). Alert on: HTTP 5xx in the access log, `email ... gave up`, a growing `email_outbox` with `status='pending'`, `/ready` failing, payouts in `held` for days. Optional: set up an uptime check on `/ready`.

## 8. Before real money
1. **Payments (Razorpay is built in):**
   - Create a Razorpay account; in the dashboard turn on **automatic capture**.
   - Test mode first: put the test `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` in `/etc/project-party/api.env` with `PAYMENT_PROVIDER=razorpay`.
   - Dashboard > Webhooks: URL `https://app.example.com/api/v1/webhooks/payments`, events **payment.captured** and **payment.failed**, and a secret that you also set as `PAYMENT_WEBHOOK_SECRET`.
   - Pay with Razorpay's test card/UPI and check: the ticket appears; a failed payment shows an error and can be retried; cancelling a booking shows the refund in Razorpay; replaying the webhook from the dashboard changes nothing.
   - The adapter (`api/app/adapters/payments.py`, `RazorpayGateway`) was written from Razorpay's public documentation and tested against a fake server, **not against Razorpay itself**. Do the test-mode run above before switching to live keys.
2. **Identity:** a paid ID-verification service and payout-name matching (see `docs/TRUST-AND-FRAUD.md`).
3. **Legal:** have a lawyer replace the template pages (terms, privacy, refunds, host agreement) and check GST on the platform fee.
4. **Pay hosts:** use Admin > Payouts: download the CSV, transfer from your bank/UPI, then record each bank reference with "Mark paid".
