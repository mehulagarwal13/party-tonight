# Three-person split from S4 onward

> **Status: all three plans are complete and merged.** See each plan's status note, and `PRODUCTION.md` for what remains before real users.

Read this first, then your own plan. Slices S1 to S3 are done and shared (see section 1). The remaining work (slices S4
to S14; the S-numbers are just labels, and every step in your own plan is self-contained) is split by area. Each person owns
their area end to end: tables, services, endpoints, jobs, screens and tests.

| Branch | Person | Area | Plan |
|---|---|---|---|
| `dev-c` | you | **Host side** | `DEV-C-HOST-PLAN.md` |
| `dev-b` | Bhawna | **Guest side** | `DEV-B-GUEST-PLAN.md` |
| `dev-a` | Kashvi | **Platform, trust and money** | `DEV-A-PLATFORM-PLAN.md` |

The branch-to-area mapping for dev-a and dev-b is a proposal; swap the two plans if you prefer, nothing else changes.
Zero-cost rule still applies: no paid service. Payments, OTP, KYC and SMS stay as free stand-ins behind interfaces.

## 1. What already exists (do not rebuild)
Run `cd api && .venv/bin/pytest -q` (114 tests) and `cd web && npm test` (34 tests) to see the base is green.

| Area | Already built |
|---|---|
| Core | SQLite-first DB layer, UTC datetimes, `clock.utcnow()`, one transaction per request (`DbSession`), job runner, storage, adapters, error shape with field errors, test harness (`make_user`, `make_party`, `make_booking`, `auth`, `freeze_time`) |
| Accounts | Register, login, rotating refresh tokens, `/me`, `/u/{username}`, photo upload |
| Listings | Party/tier/photo/private-address models, host draft/tier/photo/submit endpoints, admin approve/reject, 3-step editor |
| Discover | Feed with filters and cursor pagination, public party page (never the address), seed script, feed and party screens |
| New shared contracts (this commit) | `Booking` and `Waitlist` models; `address_for`; QR token make/parse; `quote`; `age_gate`; stubs listed in section 2 |

## 2. Contracts between people (the only functions you call across areas)
Signatures are fixed. A stub raises `NotImplementedError` until its owner builds it; **code against the signature and test
with the factories**, do not wait. All functions run inside the caller's transaction, only `flush()`, and never commit.
To change a signature, open an issue and get both sides to agree first.

| Function (file) | Owner | Called by | Rule |
|---|---|---|---|
| `create_booking(session, guest_id, tier_id, quantity, note)` (`services/bookings.py`) | dev-b | dev-b API | Instant: atomic hold, `pending_payment`, 10 min. Request mode: `requested`, no hold |
| `approve_request` / `reject_request(session, booking_id, host_id)` | dev-b | dev-c host endpoints | Approve holds seats for 2 h |
| `confirm_booking(session, booking_id)` | dev-b | dev-a webhook | `pending_payment -> confirmed`, `held -> sold`; idempotent; raises 409 `booking_expired` if the hold already lapsed |
| `cancel_booking(session, booking_id, by)` | dev-b | dev-b guest cancel, dev-c host cancel | Frees seats, sets `cancelled_by_*`, calls `refund_booking` if paid, offers the waitlist |
| `start_payment(session, booking) -> PaymentOrder` (`services/payments.py`) | dev-a | dev-b checkout | Creates payment row and gateway order |
| `refund_booking(session, booking_id, reason) -> RefundResult` (`services/refunds.py`) | dev-a | dev-b `cancel_booking`, dev-a webhook (late payment) | Idempotent per (booking, reason) |
| `refund_all_for_party(session, party_id)` | dev-a | admin tools only | Host cancel uses `cancel_booking` per booking instead |
| `refund_preview(booking, actor, now)` | dev-a | dev-b cancel screen | Pure function; shows refund before confirming |
| `quote(price, quantity, fee_bps, commission_bps)` (`services/pricing.py`) | **built** (dev-a owns changes) | dev-b, dev-c | Half-up paise; never computed in the browser |
| `age_gate(dob, min_age, on)`, `require_verified`, `require_host` (`services/verification.py`) | dev-a | dev-b booking, dev-c host endpoints | 403 `underage` / `not_verified` |
| `send_notification(session, user_id, kind, data)` (`services/notifications.py`) | dev-a | everyone | Inserts a row in the caller's transaction |
| `address_for(session, party_id, user_id)` (`services/access.py`) | **built** (dev-c owns changes) | dev-b tickets | The only place address visibility is decided |
| `make_ticket_token` / `parse_ticket_token` (`services/tickets.py`) | **built** (dev-b owns changes) | dev-b tickets, dev-c check-in | HMAC token, nothing stored |
| `set_status(party, to)` (`services/parties.py`) | **built** (dev-c) | dev-a admin queue | Transition table |
| `Review`, `Report` tables | dev-c | dev-a payouts and admin read them | An open report pauses a payout |

Hard rules that cross areas:
1. Only `services/bookings.py` changes `ticket_tiers.sold` and `ticket_tiers.held`.
2. A payment is confirmed only by the signed webhook, never by the frontend.
3. The exact address is read only through `address_for`.
4. `models/enums.py` changes need all three people to approve.
5. The booking-status flow is: `requested -> pending_payment -> confirmed -> checked_in -> completed`, with exits `expired`,
   `rejected`, `cancelled_by_guest`, `cancelled_by_host`, `refunded`.

## 3. Schedule
Each sprint ends with a demo. The sprint-1 demo needs all three people.

| Sprint | Demo | dev-c (host) | dev-b (guest) | dev-a (platform) |
|---|---|---|---|---|
| 1 | A guest books, mock-pays, gets a QR ticket; the host scans it | H1 check-in API, H2 scanner, H3 guest list | G1 booking core, G2 checkout, G3 my tickets | P1 payments and webhook, P2 pricing settings |
| 2 | Full listing wizard; verified hosts and guests; admin queue UI | H4 full wizard | G4 request-to-join, G5 attendees | P3 verification and host unlock, P4 admin |
| 3 | Cancel and refund end to end | H5 dashboard, H6 host cancel, strikes, lifecycle | G6 guest cancel | P5 refund engine |
| 4 | Payouts, reviews, reports, notifications, polish | H7 share card, H8 reviews and reports | G7 waitlist, G8 live seats and PWA | P6 payouts, P7 notifications, P8 admin money pages, P9 hardening |

Last 3 days of sprint 4: stop features, bug bash on 360 px phones, run the launch-gate tests in section 6.

## 4. Working rules
- Work on your own branch (`dev-a`, `dev-b`, `dev-c`) in short slices; open PRs into `main`, reviewed by one other person, CI green, under about 400 lines when possible.
- Merge `main` into your branch daily so you never drift.
- CODEOWNERS maps folders to owners; a PR touching another area needs that owner's review.
- A model change in a shared table needs a heads-up in the group chat. Tables are created from models at dev startup; after pulling a model change delete `api/dev.db` and re-run `python -m app.scripts.seed`.
- Every PR carries tests; permission rules need a test that attacks them as another user.
- After changing an endpoint run `cd web && npm run gen:api` in the same PR.
- Pull requests that touch `models/enums.py`, `core/` or `services/access.py` need two approvals.

### Merge hot spots and how they are avoided
| File | Avoidance |
|---|---|
| `api/app/main.py`, `web/src/app/router.tsx` | Routers and routes are auto-mounted: add `routers/<name>.py` with `router`, or `features/<name>/routes.tsx` with `routes` |
| `web/src/app/Layout.tsx` | Add tabs in your own `features/<name>/nav.ts` (`navItems`) |
| `api/app/models/__init__.py` | Models are auto-imported: add `models/<name>.py` |
| `web/src/types/api.ts` | Generated; on conflict, re-run `npm run gen:api` instead of merging by hand |
| `docs/SEAMS.md` | Contracts only; append, never rewrite another owner's rows |

## 5. Who owns which files
| Owner | API | Web |
|---|---|---|
| dev-c (host) | `routers/host_*.py`, `routers/reviews.py`, `routers/reports.py`, `routers/party_share.py`, `services/parties.py`, `services/party_rules.py`, `services/access.py`, `services/reviews.py`, `models/party.py`, `models/review.py`, `workers/party_lifecycle.py` | `features/host/`, `features/reviews/` |
| dev-b (guest) | `routers/bookings.py`, `routers/parties.py`, `services/bookings.py`, `services/discover.py`, `services/tickets.py`, `models/booking.py`, `workers/holds.py`, `workers/waitlist.py` | `features/feed/`, `features/party/`, `features/booking/`, `features/tickets/`, `components/ui/` |
| dev-a (platform) | `core/`, `adapters/`, `routers/auth.py`, `routers/me.py`, `routers/admin*.py`, `routers/webhooks.py`, `routers/dev.py`, `services/auth.py`, `services/profiles.py`, `services/payments.py`, `services/refunds.py`, `services/pricing.py`, `services/verification.py`, `services/notifications.py`, `models/user.py`, `models/profile.py`, `models/payment.py`, `workers/payouts.py`, `workers/reminders.py`, `.github/` | `features/auth/`, `features/profile/`, `features/admin/`, `features/notifications/` |

`components/ui/` (the design system) is owned by dev-b; others change it through small PRs.

## 6. Launch-gate tests (all must pass before we call it done)
| Test | Owner |
|---|---|
| 50 parallel bookings never oversell; a hold expires after 10 minutes; waitlist order respected | dev-b |
| Address hidden until a booking is confirmed (matrix test exists); first-time cap 30; edits locked after sales | dev-c |
| Reused or forged QR rejected; another host cannot scan | dev-c |
| Webhook replay is a no-op; bad signature and amount mismatch rejected; late payment is refunded | dev-a |
| Every refund-matrix cell and boundary | dev-a |
| Payout held while a report is open; replay safe | dev-a |
| Under-18 blocked; non-admin blocked from admin; suspended user cannot sign in, book or host | dev-a |
| Public profile exposes only safe fields (exists) | dev-a |
| Host cancel refunds every guest and adds one strike; three strikes block hosting | dev-c |

## 7. Decisions already made (do not reopen without all three agreeing)
SQLite for development (Postgres by changing `DATABASE_URL`); own auth; no "served alcohol" at launch; booking quantity 1 to 4;
partial refund keeps the host's unrefunded ticket part minus commission, guest fee not refunded on guest cancel;
email + password login with a mock phone OTP; all payment, KYC and SMS providers are mocks until a paid launch.
