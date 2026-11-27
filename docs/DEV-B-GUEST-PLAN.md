# dev-b plan: guest side

> **Status: complete.** G1 booking core (50 simultaneous bookings never oversell, mutation-checked), G2 checkout, G3 tickets with
> QR, G4 request-to-join, G5 attendees, G6 guest cancel with the refund shown first, G7 waitlist, G8 live seats, installable
> PWA with offline tickets, and legal page templates are built and tested. Verified end to end in real browsers: book, pay,
> ticket, waitlist, cancel, and the host scanning the QR with a camera.

Branch `dev-b`. Read `PLAN-SPLIT.md` first (contracts, rules, schedule). Mission: **a guest finds a party and books a seat in
under a minute, and always knows their ticket is safe.** You own booking, seat holds, checkout, tickets, guest cancel,
waitlist, live seats and the installable app, plus the design system.

Already built for you: the feed and filters, the public party page (Book button is disabled with "Booking opens soon"),
the `Booking` and `Waitlist` models, `quote`, `address_for`, QR token make/parse, `age_gate`, design tokens and base
components. Stubs you must make real are in `services/bookings.py`.

Files you own: `routers/bookings.py`, `routers/parties.py`, `services/bookings.py`, `services/discover.py`, `services/tickets.py`,
`models/booking.py`, `workers/holds.py`, `workers/waitlist.py`, `web/src/features/{feed,party,booking,tickets}/`, `web/src/components/ui/`.

Contracts you consume: `start_payment`, `refund_booking`, `refund_preview`, `send_notification`, `require_verified` (dev-a).
Contracts you provide: `create_booking`, `approve_request`, `reject_request`, `confirm_booking`, `cancel_booking`, ticket tokens.
Until dev-a ships `start_payment`, develop checkout against a monkeypatched stub in tests; the mock gateway arrives in sprint 1.

## Sprint 1: book, pay, ticket

### G1 Booking core (the riskiest piece; do it first)
| | |
|---|---|
| Build | `services/bookings.py` real implementations of `create_booking` and `confirm_booking`; `routers/bookings.py`: `POST /bookings {tier_id, quantity, note?}`, `GET /me/bookings?scope=upcoming\|past` (cursor), `GET /me/bookings/{id}`; `workers/holds.py` |
| `create_booking` checks | Party `live`, in the future; the guest is not the host; the tier is on sale (`sale_ends_at`); quantity 1 to 4; `age_gate(profile.dob, party.min_age)`; guest not suspended; one active booking per party (the partial unique index; map its `IntegrityError` to 409 `already_booked`) |
| Instant mode | **One atomic statement** to hold: `UPDATE ticket_tiers SET held = held + :n WHERE id = :id AND sold + held + :n <= quantity`; zero rows -> 409 `sold_out`. Price via `quote(...)` using `settings.guest_fee_bps` and the host's commission, stored on the booking (`amount_paise`, `fee_paise`, `commission_bps`). Status `pending_payment`, `hold_expires_at = now + 10 min`. A free tier skips payment: move seats straight to `sold` and confirm |
| Request mode | Status `requested`, no seats held, price stored. Host approval (S8) does the hold |
| `confirm_booking` | Atomic `UPDATE bookings SET status='confirmed' WHERE id=:id AND status='pending_payment'`; on one row updated, `held = held - n, sold = sold + n`. Already confirmed returns the booking unchanged. If the booking is `expired`, raise 409 `booking_expired` (dev-a's webhook refunds late payments) |
| Expiry job (every 30 s) | For `pending_payment` bookings past `hold_expires_at`: `UPDATE ... SET status='expired' WHERE id=:id AND status='pending_payment'`; if one row, release `held`. Idempotent; then call the waitlist offer (G7) |
| Tests | **50 parallel requests never oversell** (file DB, `asyncio.gather`); exactly `quantity` bookings succeed, the rest get `sold_out`; hold expires after 10 min with a frozen clock and seats come back; running the job twice releases once; same guest twice gets `already_booked`; underage guest blocked; host cannot book own party; free tier confirms instantly; `confirm_booking` twice is safe; confirming an expired booking raises `booking_expired` |
| Done when | The 50-parallel test passes and seat counters always satisfy `sold + held <= quantity` (the DB constraint backs this up) |

### G2 Checkout `/p/:slug/book`
Enable the Book button (still disabled for sold out, sales ended, ended or cancelled; sign-in redirect when signed out). The page: choose tier and quantity (1 to 4), price breakdown from the API response (ticket, platform fee, total; never computed in the browser), a countdown from the server's `hold_expires_at` (guard against clock skew by using server-supplied remaining seconds), **Pay** calls `POST /bookings/{id}/pay` (which calls dev-a's `start_payment`), then opens the mock pay sheet in dev and polls `GET /me/bookings/{id}` every 2 s until `confirmed`. The page never marks anything paid; only the webhook does. Handle: hold expired (offer to start again), payment failed (hold remains until it expires), double-click safe, offline errors. Tests: vitest for the countdown and state mapping; Chrome run of the full flow at 360 px.

### G3 My tickets `/tickets` and `/tickets/:id`
`GET /me/bookings/{id}` returns the QR token (only when `confirmed` or `checked_in`), the address **via `address_for` only**, the amounts and `can_cancel`. Screen: upcoming and past lists, ticket page with a large QR (`qrcode` library, high contrast, brightness-friendly), address and notes, host first name. Add the tab in `features/tickets/nav.ts`. Tests: a guest with a `pending_payment` booking receives no address and no QR token; another guest's booking is a 404; the JSON never contains the address before confirmation. Done when a confirmed guest sees address and QR and a non-confirmed guest sees neither.

## Sprint 2

### G4 Request-to-join
Guest side: a note field on the party page for request-mode parties, status `requested` shown on tickets, a pay button once approved (2 h window with countdown), clear rejected and expired states. Service side: real `approve_request` (host-only: `booking.party.host_id == host_id` else 404; holds seats atomically; status `pending_payment`; `hold_expires_at = now + 2 h`; notify guest) and `reject_request`. dev-c's host endpoints call these; they are tested with `make_booking(status=requested)`. Tests: only the party's host can approve; approving a sold-out tier fails cleanly with `sold_out`; approve twice is safe.

### G5 Attendees preview
`GET /parties/{id}/attendees` (signed in): confirmed and checked-in guests, **first name, photo, age range and interests only**, limit 12, plus a count; avatars row on the party page; the "coming solo" tag when quantity is 1. Test: walk the JSON, no phone, full name, email or dob.

## Sprint 3

### G6 Guest cancel
`GET /me/bookings/{id}/cancel-preview` (dev-a's `refund_preview`) and `POST /me/bookings/{id}/cancel`. Real `cancel_booking(by="guest")`: allowed from `requested`, `pending_payment`, `confirmed`; atomic status change to `cancelled_by_guest`; frees seats (`held` for unpaid, `sold` for paid); calls `refund_booking` for paid bookings; then offers the waitlist. UI shows the exact refund before the guest confirms. Tests: each status; seats returned; double cancel is a 409; the refund call receives the right reason; another guest cannot cancel it. Also implement `by="host"` and `by="admin"` paths (dev-c's host cancel and dev-a's admin call them).

## Sprint 4

### G7 Waitlist
`POST /parties/{id}/waitlist` for sold-out tiers (one entry per guest per tier). `offer_next(session, tier_id)` after a cancel or expiry: the first `waiting` entry whose quantity fits gets a held booking for 30 minutes and a notification; `workers/waitlist.py` expires unclaimed offers and passes the seat on. Tests: strict order; skips entries that do not fit; an expired offer moves on; nobody is offered twice.

### G8 Live seats, PWA, polish
Seats-left polling hook (5 s, paused when the tab is hidden); `vite-plugin-pwa` manifest and icons; cache `GET /me/bookings/{id}` so a ticket opens offline; loading, empty and error states audit on every screen you own; static legal page templates (terms, privacy, community, refunds; clearly marked as templates, not legal advice). Dark mode visual pass on all screens. Lighthouse PWA check passes.

## Your launch-gate tests
50 parallel bookings never oversell; hold expires after 10 minutes; waitlist order respected; no address or QR before confirmation;
attendee payload is safe.

## Definition of done for every step
Endpoint plus tests plus screen at 360 px; seat counters only changed inside `services/bookings.py`; `npm run gen:api` run;
`ruff`, `mypy`, `pytest`, `eslint`, `tsc`, `vitest` and the build all pass; PR reviewed by someone else.
