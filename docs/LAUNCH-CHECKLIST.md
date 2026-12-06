# Launch checklist (owner)

What is built is in `docs/PLAN-LAUNCH.md`; this page is what only you can do. Tick them in order.

## Before anything goes live (blocking)

1. **Razorpay, in writing.** Ask Razorpay support which product may hold and pay out host money: **Route** (they hold it, hosts are linked accounts) or **RazorpayX** (we hold it, UPI payouts). Holding other people's money can need an RBI payment-aggregator authorisation. Until you have the answer in writing, keep `PAYOUT_MODE=manual` (payouts stay the CSV and "Mark paid" flow). Details: `docs/MONEY-FLOW.md`, "Go-live with Razorpay".
2. **Razorpay test mode first.** Test keys, a test booking, a test refund, a test payout. Subscribe the webhook events listed in `docs/MONEY-FLOW.md`. Only then live keys. Nothing here has run against real Razorpay yet: all adapter tests use a fake server.
3. **Lawyer review** of every text in `web/src/features/legal/pages/Legal.tsx` and `api/app/services/legal_docs.py` (they are templates). Work through the ten decisions at the end of `docs/LEGAL.md`, in particular: the alcohol age (the code uses 21; several states need 25, see `MIN_AGE_FOR` in `api/app/services/party_rules.py`), whether ticketed parties count as public events (police permission, music licence), the arbitration city.
4. **Fill the blanks** shown in [square brackets] in the legal pages (company name, address, GSTIN, grievance officer) and set `LEGAL_CITY` in the server environment.
5. **Company basics** from the pre-launch checklist in `docs/LEGAL.md`: registration, GST, a named grievance officer in India, insurance.

## Deploy day

1. `docs/DEPLOY.md` steps 1 to 4 (server, `api.env` from `deploy/env.production.example`, run). `alembic upgrade head` runs before every start (head is 0021).
2. Make your admin account (`python -m app.scripts.make_admin`), sign in, open **Admin > Health**: everything should read OK (jobs, mail, the real payment gateway).
3. **Admin > Fees**: set the guest fee and host commission. **Admin > Finance**: check "Reconciled: OK" after the first test booking.
4. Backups (`deploy/backup.sh`, `docs/DEPLOY.md` step 5) on day one.
5. Book one real ticket with a real card for a small amount and refund it from **Admin > Bookings**.

## First week

- Watch **Admin > Health** and **Finance** daily. A failed payout shows in Finance with a Retry button.
- Turn `PAYOUT_MODE` to automatic (Admin > Finance) only after one test payout worked and the Razorpay answer is in hand. Set a payout ceiling so large payouts need your approval.
- TDS and GST are recorded but not filed or remitted by the app: agree the rate and the process with your accountant.

## Known gaps (honest list)

- Route needs a host KYC onboarding flow that is not built; an admin pastes a host's `acc_...` id by hand.
- A refund, lost chargeback or bank reversal after a payout was sent is flagged but not clawed back automatically.
- Retention and purge jobs promised in the privacy text do not exist yet; the face-data consent screen before the camera is not built; the agreements are English only.
- Hindi covers the guest journey and the new hub, not the host tools or admin.
- No store app yet (installable web app only).
