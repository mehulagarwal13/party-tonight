# Launch plan (night of 2026-12-06)

Goal: a product that can be deployed the next day. Every workstream below is owned by one agent, in its own files, with its own migration number, so they can run in parallel in one working tree.

## Rules for everyone

- Read `docs/ENGINEERING.md`, `docs/SEAMS.md` and the existing code in your area first. Reuse before writing. Minimal code, no unrequested abstractions.
- Money is integer paise, computed only on the server. Every unique key that protects money lives in the schema. Admin actions write an audit row (`services/audit.write_audit`) in the same transaction.
- Mobile first. The people using this are on phones: 360 to 430 px wide, thumb-reachable actions, 44 px tap targets, sticky bottom actions, safe-area insets, skeleton loaders, no horizontal scroll. Zomato is the UX reference; keep the beige and black tokens in `web/src/index.css`.
- Zero paid services. Anything that needs one (real payouts, SMS) goes behind an adapter with a working mock, like `adapters/payments.py`.
- Do NOT touch the host listing editor (`web/src/features/host/steps/*`, `PartyEditor.tsx`, `StepFooter.tsx`, `required.ts`, `useAdvance.ts`): another agent owns it. Do not touch `api/app/services/discover.py`, `api/app/scripts/bulk_seed.py` or `api/pyproject.toml` either.
- Never `git add -A`, never commit, never push, never force anything. The coordinator commits. Do not create branches.
- Migrations are Alembic files in `api/alembic/versions/`, named `00NN_name.py` with `revision = '00NN'` and `down_revision = '00(NN-1)'` exactly as in `0016_job_status.py`. Numbers are fixed per workstream: **0017 money, 0018 offers, 0019 points, 0020 consent**. Use `op.batch_alter_table` for SQLite. Enum columns are `str_enum(...)` (a CHECK constraint on a VARCHAR): adding a member needs the constraint recreated in the migration.
- New API routers are auto-mounted (any `app/routers/*.py` with `router`). New web features are auto-registered through `src/features/<name>/routes.tsx` and `nav.ts`. Prefer new files over edits to shared ones; when you must edit a shared file, make a small exact edit and re-read the file first, because other agents edit in parallel.
- Tests: add focused pytest tests for real logic (every money rule, every limit, every permission). Before you finish run, from `api/`: `.venv/bin/ruff check . && .venv/bin/ruff format <your files> && .venv/bin/mypy app && .venv/bin/python -m pytest -q -p no:cacheprovider`, and from `web/`: `npx tsc --noEmit && npx eslint src && npx vitest run`. Run `npm run gen:api` in `web/` after changing API schemas (it rewrites `web/src/types/api.ts` and `openapi.json`; re-run it, never hand-edit).
- Real-browser check: start your own API and web on your own ports with a scratch database (never use `api/dev.db`): `DATABASE_URL=sqlite+aiosqlite:///<scratch>/x.db ENVIRONMENT=dev FACE_BACKEND=fake CORS_ORIGINS='["http://localhost:<webport>"]' .venv/bin/uvicorn app.main:app --port <apiport>` after `python -m app.scripts.seed`; web: `VITE_API_URL=http://localhost:<apiport> npx vite --port <webport> --strictPort`. Chrome is at `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`; playwright-core is in `e2e/node_modules`. Look at screenshots at 390 px wide. Stop your servers when done.
- Ports: money 8201/5201, offers 8202/5202, points 8203/5203, consent 8204/5204, ui 8205/5205, content 8206/5206.
- Finish with a short report: what you built, files touched, tests added, what is NOT done.

## Money architecture (decided)

1. **Everything guests pay lands in one platform account** (the gateway account; mock today). Each payment is a row in `payments`. Nothing goes to a host at booking time.
2. **Ledger** (`ledger_entries`, append-only, double-entry-lite): every money event writes balanced lines between accounts `escrow` (guest money we hold for hosts), `platform_revenue` (service fee + commission, recognised when the payout is created), `host_payable` (what we owe a host once released), `gateway_out` (money sent out), `refunds_out`, `tds_withheld`, `platform_promo` (discounts we fund). The admin Finance screen shows each balance and a reconciliation check: collected minus refunded minus paid out minus revenue minus withheld equals escrow still held.
3. **Release rules stay as they are** (`services/payouts.py`): an ended party's payout is released after `end_at + delay` (24 h new host, shorter for trusted), unless an open report or an open chargeback pauses it, or nobody checked in (held for a decision).
4. **Automatic payout**: released payouts are sent by a worker through a `PayoutGateway` adapter (`mock` now, `razorpayx` stub later) to the host's UPI id, using the payout id as the idempotency key. Status machine: `released -> processing -> paid | failed`. Failed sends retry with backoff (max 5) and then wait for an admin, who can retry or pay by hand (the existing CSV and "Mark paid" flow stays as the manual fallback). A settings switch `payout_mode` = `auto` | `manual` (default `manual` until a real gateway key exists), a per-payout ceiling `auto_payout_max_paise` above which an admin must approve, and the existing payout-handle cooldown still applies.
5. **TDS (section 194-O)**: setting `tds_bps` (default 0). When above zero, that share of the host's net is withheld at payout, recorded in the ledger as `tds_withheld`, and shown on the host's statement.
6. **Legal note for the owner**: in India, holding other people's money and paying it onward is "payment aggregation" and needs an RBI authorisation. The safe production design is to use a licensed gateway's marketplace product (for example Razorpay Route: the gateway holds the money and settles to linked host accounts) so we never hold funds ourselves. The adapter is shaped for that. This must be written up in `docs/MONEY-FLOW.md`.

## Workstreams and owners

| # | Workstream | Owns (new files unless noted) |
|---|---|---|
| 1 | Money: ledger, auto payouts, admin Finance | `models/ledger.py`, `adapters/payouts.py`, `services/ledger.py`, `services/payout_transfer.py`, `workers/transfers.py`, `routers/admin_finance.py`, migration 0017, `web/src/features/admin/pages/FinanceTabs.tsx`, `docs/MONEY-FLOW.md`; small edits to `models/enums.py` (PayoutStatus), `services/payouts.py`, `services/admin_ops.py`, `services/settings.py`, AdminPage tab list |
| 2 | Offers (Zepto/Blinkit style, platform-funded, auto-applied) | `models/offer.py`, `services/offers.py`, `routers/offers.py`, `routers/admin_offers.py`, migration 0018, `web/src/features/offers/*`, `web/src/features/admin/pages/OffersTab.tsx`; small edits to `services/promotions.py` and the booking/quote path |
| 3 | Points, levels, leaderboard, referral points | `models/points.py`, `services/points.py`, `workers/points.py`, `routers/points.py`, migration 0019, `web/src/features/points/*` |
| 4 | Legal: e-consent, versioned documents, brainstorm | `models/consent.py`, `services/consent.py`, `services/legal_docs.py`, `routers/legal.py`, migration 0020, `docs/LEGAL.md`, `web/src/features/legal/*`, `web/src/features/consent/*`; small edits to booking and host-submit paths to require consent |
| 5 | UI and dashboards: host dashboard, "my" dashboard for every user, mobile polish | `web/src/features/host/pages/{HostDashboard,EarningsPage}.tsx`, new `web/src/features/home` (user hub), `components/ui/*`, `index.css`, feed/party/ticket/profile visuals |
| 6 | Reels content: 30 days of scripts, captions and video recordings | `/Users/mehul/Desktop/New Folder/Project-Party-Content/` (outside the repo) |
