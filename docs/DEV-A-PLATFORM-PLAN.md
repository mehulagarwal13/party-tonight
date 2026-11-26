# dev-a plan: platform, trust and money

> **Status: complete.** P1 payments and P2 pricing settings (Kashvi), P3 verification and host onboarding, P4 admin and audit,
> P5 refund engine, P6 payouts, P7 notifications, P8 admin money pages and P9 hardening are built and tested. Production
> notes and what is deliberately not done (Alembic, backups): `docs/PRODUCTION.md`.

Branch `dev-a`. Read `PLAN-SPLIT.md` first (contracts, rules, schedule). Mission: **everyone is signed in safely, money is
always correct, and the system stays up.** You own payments and the webhook, pricing, refunds, payouts, verification, admin,
notifications, and the infrastructure everyone builds on.

Already built for you: auth (register, login, refresh), profiles, `quote`, `age_gate`, the payment gateway interface
(`adapters/payments.py`), the job runner, OTP console sender, storage, CI workflows, admin approve/reject for listings.
Stubs you must make real: `services/payments.py`, `services/refunds.py`, `services/notifications.py`,
`require_verified`, `require_host`.

Files you own: `core/`, `adapters/`, `routers/{auth,me,admin*,webhooks,dev}.py`, `services/{auth,profiles,payments,refunds,pricing,verification,notifications}.py`,
`models/{user,profile,payment,...}.py`, `workers/{payouts,reminders}.py`, `.github/`, `web/src/features/{auth,profile,admin,notifications}/`.

Contracts you consume: `confirm_booking` (dev-b), `Report` table (dev-c). Contracts you provide: `start_payment`, `refund_booking`,
`refund_preview`, `refund_all_for_party`, `age_gate`, `require_verified`, `require_host`, `send_notification`.

## Sprint 1: money in

### P1 Payments, webhook, mock gateway (S4)
| | |
|---|---|
| Models | `Payment` (booking_id, gateway, gateway_order_id, gateway_payment_id unique, status `created/captured/failed/partially_refunded/refunded`, amount_paise, raw JSON); `WebhookEvent` (provider, event_id; **unique (provider, event_id)**) |
| Gateway | `MockGateway` implementing `PaymentGateway`: `create_order` returns `mock_order_<uuid>`; `verify_webhook` is HMAC-SHA256 of the raw body with `payment_webhook_secret` compared in constant time; `parse_event`; `refund` is instant and idempotent by `idempotency_key`. `get_gateway()` dependency so tests can override |
| `start_payment(session, booking)` | Booking must be `pending_payment` and not expired; amount = ticket + fee as stored on the booking; **idempotent**: a second call returns the existing order. Wire dev-b's `POST /bookings/{id}/pay` to it |
| Webhook | `routers/webhooks.py`: `POST /webhooks/payments` reads the **raw body**; invalid signature -> 400. `services/payments.handle_event`: insert the `WebhookEvent`; if it already exists return 200 and do nothing (replay); `payment.captured`: the event amount must equal the payment amount (else reject), mark captured, call `confirm_booking`; `payment.failed`: mark failed (the booking waits for its hold to expire) |
| Late payment | If `confirm_booking` raises `booking_expired` (hold lapsed before the money arrived), mark the payment captured and immediately refund it in full (ticket and fee) with `refund_booking(reason=admin)` |
| Dev endpoint | `routers/dev.py` (only when `environment == "dev"`): `POST /dev/mock-pay/{order_id}?outcome=success\|fail` builds a signed event and calls `handle_event` **in-process, exactly like a real webhook**. The frontend never confirms a payment itself |
| Tests | Bad signature 400; replay is a no-op; 20 parallel identical events confirm once; amount mismatch rejected; failed event does not confirm; late payment is refunded; `start_payment` twice returns the same order; dev endpoint is absent outside dev |
| Done when | A mock payment confirms a booking end to end (with dev-b's checkout) and a replay changes nothing |

### P2 Pricing settings
`Setting` table (key, value) seeded with `guest_fee_bps` and `host_commission_bps` (defaults 500); `services/settings.py` cached read; `PATCH /admin/settings` (admin, audited); `HostAccount.commission_bps_override` with `override_until` for the launch offer. `services/pricing.quote` stays pure; add `fees_for_host(session, host_id)` that returns the effective rates. Tests: override applies only before `override_until`; changing a rate does not alter old bookings (they store `commission_bps`).

## Sprint 2: trust

### P3 Verification, phone OTP, host unlock (S7)
| | |
|---|---|
| Verification | `Verification` model; `POST /verification/declare {dob}` -> `pending`; admin approves or rejects in P4; real `require_verified` (verified, phone verified, 18+): 403 `not_verified` / `underage`; replace the stub. We store only the result, never ID images |
| Phone OTP | `POST /auth/otp/request`, `/auth/otp/verify`: 6 digits stored hashed, expire in 5 min, 5 attempts, 3 requests per hour per phone; `ConsoleSender`; `OTP_DEV_CODE` for local dev |
| Host unlock | `HostAccount` (payout handle, agreement time); `POST /host/onboard {payout_handle, agreement}`; real `require_host` dependency (verified + onboarded + not blocked). **Tell dev-c** so `routers/host_parties.py` swaps the `is_host = True` shortcut for `Depends(require_host)` |
| Tests | Expiry (frozen clock), attempt lock, reuse, underage, onboarding gate, unverified user cannot book or host |

### P4 Admin (S7)
Audit log table plus `write_audit(session, actor, action, target, data)`; every admin action writes one. Admin web at `/admin`: listing review queue with preview, users (search, suspend, unsuspend), verifications to approve, audit log view. Suspend sets `profiles.status`; the login check already blocks suspended users. Optional TOTP 2FA with `pyotp` (free). Tests: non-admin 403 everywhere, every action has an audit row, suspended user cannot sign in, book or host, a suspended host's listings drop out of the feed (already tested).

## Sprint 3: money out

### P5 Refund engine (S9)
| | |
|---|---|
| Model | `Refund` (booking, payment, amount_paise, reason `guest_cancel/host_cancel/admin`, status, gateway_ref; **unique (booking_id, reason)**) |
| `refund_preview(booking, actor, now)` (pure) | Ticket refund percentage by policy and hours before `start_at`: **flexible** 100 / 100 / 50, **moderate** 100 / 50 / 0, **strict** 50 / 0 / 0 for 72 h or more, 24 to 72 h, under 24 h (exactly 72 h and exactly 24 h fall in the better window). Platform fee is never refunded on guest cancel. Host cancel: 100% of ticket and fee. After start: 0. Unpaid bookings: nothing to refund |
| `refund_booking` | Loads the captured payment, calls `refund_preview`, inserts the refund row, calls the gateway with an idempotency key, marks processed, updates the payment to `partially_refunded` or `refunded`. A repeat call returns the same refund. `refund_all_for_party` loops over paid bookings (admin tool) |
| Tests | **Every cell of the matrix and both boundaries**, host cancel, after start, unpaid, double call, partial refund keeps the right amounts for payout maths |
| Done when | The docx refund table matches the tests exactly |

## Sprint 4

### P6 Payouts (S11)
`Payout` model (party unique, host, amount, status `held/paused/released`, `release_after`); `workers/payouts.py` every 5 min: for `completed` parties with `end_at + 24 h <= now`, if any `Report` for the party is `open` -> `paused`, else compute the host net per booking (kept ticket minus commission on it using the stored `commission_bps`) and mark `released`. Unique (party) keeps reruns safe. Admin retry endpoint. Tests: open report pauses, closing it releases next run, partial refunds, replay safe, free parties pay nothing.

### P7 Notifications (S12)
`Notification` model; real `send_notification` (insert a row in the caller's transaction, so it vanishes with a rollback); one dict of kind -> title/body templates for the kinds in `NotificationKind`; `GET /me/notifications` (cursor) and `POST /me/notifications/read`; bell screen with 30 s polling; `workers/reminders.py` (24 h before the party; rating request 2 h after it ends). Email and SMS are log-only stand-ins behind an interface.

### P8 Admin money pages
Reports list (urgent first, resolve with notes), refunds (admin refund with reason, audited), payouts (held, paused, released, retry), settings editor. Resolving the last open report lets the payout job release.

### P9 Hardening (S14, everyone helps)
Load tests (50 parallel bookings; feed over 5,000 rows); security checklist (auth, uploads, rate limits, CORS, headers, secrets); Alembic baseline and backup note; CI health (the workflows have never run on GitHub, so confirm they are green on the first PR and fix them); production run notes listing the paid services that plug into each adapter later.

## Your launch-gate tests
Webhook replay is a no-op, bad signature and amount mismatch rejected, late payment refunded; every refund cell and boundary;
payout held while a report is open; under-18 blocked; non-admin blocked; suspended user cannot sign in, book or host.

## Definition of done for every step
Endpoint plus tests plus screen at 360 px; money only as integer paise and only computed on the server; every unique key that
protects money exists in the schema; `npm run gen:api` run; `ruff`, `mypy`, `pytest`, `eslint`, `tsc`, `vitest` and the build all
pass; PR reviewed by someone else.
