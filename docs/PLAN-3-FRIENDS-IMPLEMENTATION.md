# Project Party: implementation spec for three friends (zero cost, code only)

Companion to `PLAN-3-FRIENDS.md` (what and who). This file is how: shared foundation, data model, contracts, then each person's steps.
Step numbers here (F, A1.., B1.., C1..) replace the numbers in the overview. Stack and trade-offs are in the overview, section 1.

Roles assumed: **A = host side (Kashvi), B = guest side (Bhawna), C = platform, trust and money (you).**

---

## 0. Shared foundation (C builds it in days 1-3; A and B start their models in parallel)
Goal: after this, A and B can add a model, an endpoint and a test without asking C anything.

| # | Work | Details | Done when |
|---|---|---|---|
| F1 | DB layer, `core/db.py` | Engine from `DATABASE_URL` (default `sqlite+aiosqlite:///./dev.db`). SQLite hooks: `PRAGMA foreign_keys=ON`, `journal_mode=WAL`, `busy_timeout=5000`, and the documented SQLAlchemy recipe that sets `isolation_level=None` on connect and issues `BEGIN IMMEDIATE` on begin, so write transactions never fail with "database is locked". `UTCDateTime` type (SQLite drops time zones; this re-attaches UTC). `Base` with naming convention. `get_session` commits on success and rolls back on error, so services only `flush()` and the **caller owns commit**. | A test writes and reads a tz-aware datetime; two parallel writers both succeed |
| F2 | Core helpers | `core/clock.py` with `utcnow()` (tests freeze it for hold expiry, refund windows, payout delay). `core/config.py`: add `environment`, `jwt_secret`, `access_ttl_min=15`, `refresh_ttl_days=30`, `uploads_dir`, `payment_webhook_secret`, `otp_dev_code`. `ApiError` gets an optional `fields: dict[str, str]` returned in the body for field-level validation errors. | `/ready` still passes; error with `fields` serialises |
| F3 | Models base | `models/base.py` (id `Uuid` default uuid4, `created_at`, `updated_at`), `models/enums.py` (all status enums as `StrEnum`; see section 2), `models/__init__.py` auto-imports every module in the package so `create_all` sees every table. JSON lists (`vibe_tags`, `interests`, `rules`) use generic `JSON` (no ARRAY on SQLite). Enums stored as strings with CHECK constraints. | Adding `models/x.py` needs no edit to `__init__.py` |
| F4 | Job runner | `workers/runner.py`: in the app lifespan, discover `app/workers/*.py` that export `JOBS = [(interval_seconds, async_fn)]`; each job opens its own session, catches and logs its own errors, never dies. Tests call job functions directly with a frozen clock. | A dummy job runs every second in dev |
| F5 | Adapter skeletons | `adapters/{payments,otp,storage,verification}.py`: Protocol + provider getter used as a FastAPI dependency (`Depends(get_gateway)`) so tests can override. Bodies are filled by the owner steps below. | Importing each getter works |
| F6 | Test harness | `tests/conftest.py`: temp-file SQLite per session (not `:memory:`; parallel tests need a real file), tables created once, rows truncated between tests, `client` fixture, `make_user(role=, verified=, is_host=)`, `auth(user)` returns a Bearer header minted with the real token function, `freeze_time()`. Each owner adds `tests/factories/<area>.py`. | A test can create a user and call a protected endpoint |
| F7 | Dev tooling | `README` setup in 5 commands, `scripts/dev.sh` (run API with reload + `npm run dev`), `python -m app.scripts.seed` and `create_admin` entry points, `npm run gen:api` (openapi-typescript). | A new clone runs in under 10 minutes |

---

## 1. Conventions every PR follows
- Routers are thin (HTTP, auth, schemas); rules live in `services/`; services take `session` as the first argument and never commit.
- One router file per area keeps ownership clear: `routers/host_parties.py` (A), `routers/parties.py`, `routers/bookings.py` (B), `routers/auth.py`, `routers/webhooks.py`, `routers/admin.py` (C). File names must match CODEOWNERS patterns.
- Errors: `ApiError(status, code, message, fields=None)`. Codes are lowercase snake case and listed in the PR when new.
- Money: integer paise only. Time: UTC in the DB, IST only at the edge (`core/timewin.py` for "tonight / weekend").
- Lists use keyset (cursor) pagination on `(sort_key, id)`; no OFFSET. Every list endpoint has an index that matches its filter and sort.
- Permissions are enforced in services, and every permission rule has a test that tries the forbidden thing as another user.
- Another user's resource returns **404**, not 403, so existence is not leaked.
- Each PR: endpoint + tests + `npm run gen:api` output + screen checked at 360 px. Under about 400 lines. Reviewed by someone from another area.
- Frontend feature folder: `features/<name>/{routes.tsx, api.ts, components/, pages/}`; forms use React Hook Form + Zod; server state uses TanStack Query.
- Fonts come from `@fontsource` npm packages (bundled, no CDN), so the app works offline and leaks nothing.

---

## 2. Data model (all tables, owner in brackets)
All ids are UUIDs, `created_at/updated_at` on every table, money in paise.

**C owns**
- `users`: email (unique), phone (unique, nullable), phone_verified_at, password_hash, role (`user|admin`).
- `refresh_tokens`: user_id, token_hash, expires_at, revoked_at, replaced_by.
- `otp_codes`: phone, code_hash, expires_at, attempts, consumed_at.
- `profiles` (1:1 with users, PK `user_id`): username (unique), full_name, photo_path, dob, gender, bio, interests JSON, city, is_host, verification_status (`none|pending|verified|rejected`), rating_avg, rating_count, strikes, status (`active|suspended`).
- `verifications`: user_id, provider (`manual`), declared_dob, status, reviewed_by, reviewed_at, reason.
- `host_accounts`: user_id, payout_handle (UPI id text), agreement_accepted_at, commission_bps_override, override_until.
- `payments`: booking_id, gateway, gateway_order_id, gateway_payment_id (unique, nullable), status (`created|captured|failed|refunded|partially_refunded`), amount_paise, raw JSON.
- `refunds`: booking_id, payment_id, amount_paise, reason (`guest_cancel|host_cancel|admin`), status (`pending|processed|failed`), gateway_ref; **unique(booking_id, reason)**.
- `payouts`: party_id (**unique**), host_id, amount_paise, status (`held|released|paused`), release_after, released_at.
- `webhook_events`: provider, event_id; **unique(provider, event_id)**.
- `notifications`: user_id, kind, data JSON, read_at.
- `audit_logs`: actor_id, action, target_type, target_id, data JSON.
- `settings`: key, value (guest_fee_bps=500, host_commission_bps=500, min_alcohol_age=25, first_host_capacity=30).

**A owns**
- `parties`: host_id, slug (unique, null until submit), title, type, description, vibe_tags JSON, venue_type, start_at, end_at, capacity, min_age, alcohol_policy, food, dress_code, rules JSON, booking_mode (`instant|request`), gender_mode, cancellation_policy (`flexible|moderate|strict`), status (`draft|in_review|live|rejected|cancelled|completed`), rejection_reason, area_label, lat, lng, playlist_url, published_at. Index `(status, start_at, id)`.
- `party_private`: party_id (PK), full_address, address_notes, permit_path.
- `party_photos`: party_id, path, position; unique(party_id, position).
- `ticket_tiers`: party_id, name, price_paise, quantity, sold, held, sale_ends_at, position; CHECK `sold >= 0 AND held >= 0 AND sold + held <= quantity`.
- `reviews`: party_id, author_id, subject_id, role (`guest_to_host|host_to_guest`), stars 1-5, text; **unique(party_id, author_id, subject_id)**.
- `reports`: reporter_id, party_id, subject_id, category, details, status (`open|resolved|dismissed`), urgent, admin_notes.

**B owns**
- `bookings`: party_id, tier_id, guest_id, quantity, amount_paise (ticket total), fee_paise, commission_bps, status, hold_expires_at, checked_in_at, request_note, cancelled_at. Indexes `(party_id, status)`, `(guest_id, status)`, `(status, hold_expires_at)`. Partial unique: one active booking per guest per party.
- `waitlist`: party_id, tier_id, guest_id, quantity, status (`waiting|offered|expired|converted`), offer_expires_at.

**Enum changes versus the docx (all three must approve once, now):**
`BookingStatus` = `requested, pending_payment, confirmed, checked_in, completed, expired, rejected, cancelled_by_guest, cancelled_by_host, refunded`
(adds `requested` and `rejected` for request-to-join). `sold_out` is **derived** (seats left = 0) and not stored, so no job has to keep it in sync.
QR tickets store nothing: the token is `booking_id.HMAC(secret, booking_id)`, verified on scan, so `qr_token_hash` is dropped.

---

## 3. Contracts between people (build the stub first, merge, then use)
| Function (file) | Owner | Signature | Rule |
|---|---|---|---|
| `create_booking` (`services/bookings.py`) | B | `(session, guest, tier_id, quantity, note) -> Booking` | instant: hold seats; request mode: status `requested`, no hold |
| `approve_request` / `reject_request` | B | `(session, booking_id, host_id)` | approve holds seats, `hold_expires_at = now + 2h`, notifies guest |
| `confirm_booking` | B | `(session, booking_id)` | only from `pending_payment`; moves `held -> sold`; idempotent |
| `cancel_booking` | B | `(session, booking_id, by)` | frees seats, calls `refund_booking`, offers waitlist |
| `quote` (`services/pricing.py`) | C | `(price_paise, quantity, fee_bps, commission_bps) -> Quote(ticket, fee, commission, total_charge, host_net)` | pure; half-up rounding per booking |
| `start_payment` (`services/payments.py`) | C | `(session, booking) -> {order_id, amount_paise}` | creates `payments` row and gateway order |
| `refund_booking` / `refund_all_for_party` | C | `(session, booking_id, reason) -> RefundResult` | idempotent per (booking, reason) |
| `refund_preview` | C | `(booking, actor, now) -> (ticket_refund, fee_refund)` | pure; used by guest cancel screen |
| `require_verified`, `age_gate(profile, min_age)` | C | FastAPI dependency / helper | 403 `not_verified` or `underage` |
| `send_notification` | C | `(session, user_id, kind, data)` | inserts a row in the caller's transaction |
| `set_status` (`services/parties.py`) | A | `(session, party_id, to, actor)` | enforces the transition table; admin approve/reject calls it |
| `address_for(session, party_id, user)` | A | returns address only for the host or a `confirmed/checked_in` guest | the one place address visibility is decided |
| `PartyCard` component | B | React component | A's wizard preview imports it; publish in B1 |

Dependency order to avoid blocking: **A1 models and B7 stubs first** (C's payment code needs `confirm_booking` and `Booking`), **B1 PartyCard early** (A6 needs it), **C1 auth early** (everyone needs `get_current_user`). Until C1 lands, use `auth(user)` from the harness.

---

## 4. Dev C steps (platform, trust and money)
| Step | Build | Rules and details | Tests | Done when |
|---|---|---|---|---|
| **C1 Auth** | Models `User`, `RefreshToken`. Rewrite `core/security.py`: argon2 hashing, HS256 access token (15 min; claims `sub, role, typ, exp`), `get_current_user` that loads the user and profile status each request (401 invalid/expired, 403 `suspended`), `require_role`. `routers/auth.py`: `register`, `login`, `refresh` (rotating; reuse of a revoked token revokes the whole family), `logout`. `core/ratelimit.py`: in-memory sliding window used on register, login, OTP. | Register needs email, password (8+), username, dob (18+). Login errors are generic (no "email not found"). | valid/expired/tampered token, suspended user blocked, refresh rotation and reuse detection, 18+ rule, rate limit | Sign up and log in from curl; the old Supabase JWKS code is removed |
| **C2 Profiles** | `Profile` model; `GET/PATCH /me`; `GET /u/{username}` public. Web: login, register, profile view and edit, auth context, `lib/api.ts` refreshes once on 401. | Public view returns exactly: username, first name, photo, age range (18-21, 22-25, 26-30, 31+), interests, rating, counts. Never dob, full name, email, phone. | privacy test asserts the exact key set | Real sign-in on a 360 px screen |
| **C3 Phone OTP** | `OtpSender` + `ConsoleSender` (prints code to the server log); `POST /auth/otp/request`, `/auth/otp/verify` (signed in). | 6 digits, stored hashed, expires in 5 min, 5 attempts, 3 requests per hour per phone. `OTP_DEV_CODE` fixes the code in dev. | expiry (frozen clock), attempt lock, reuse | Phone shows as verified on the profile |
| **C4 Verification + host unlock** | Models `Verification`, `HostAccount`. `POST /verification/declare`, `GET /verification/status`; real `require_verified` and `age_gate`; `POST /host/onboard {payout_handle, agreement}`. | Verified means: admin approved, phone verified, age 18+. Onboarding needs verified, sets `is_host`, records the agreement time. | not verified, underage, onboarding gate | A user can become a host only after approval |
| **C5 Payments** | `Payment`, `WebhookEvent`, `PaymentGateway` protocol with `create_order`, `verify_webhook`, `parse_event`, `refund`; `MockGateway`. `routers/webhooks.py` (`POST /webhooks/payments`, raw body, `X-Signature` = HMAC-SHA256 with `payment_webhook_secret`). `services/payments.py`: `start_payment`, `handle_event`. Dev-only `POST /dev/mock-pay/{order_id}?outcome=success\|fail` builds and signs an event and calls the same `handle_event` (exactly like a real webhook; the frontend never confirms a payment). | `handle_event`: bad signature -> 400; insert `webhook_events` row, if it already exists return 200 and stop; captured -> amount must equal the payment amount, mark captured, call `confirm_booking`; failed -> mark failed (booking waits for expiry). | replay is a no-op; 20 parallel identical events confirm once; amount mismatch rejected; failure does not confirm | A mock payment confirms a booking end to end |
| **C6 Pricing** | `Setting` model; `services/pricing.py` `quote()`; commission override from `host_accounts` while `override_until` is in the future (launch offer). | Guest pays ticket + fee; host nets ticket - commission. Rates come from `settings`, never from the client. | table test: Rs 600 ticket -> fee 30, total 630, commission 30, host 570, platform 60; free tickets -> all zero; rounding | Checkout shows what the API returns |
| **C7 Refunds** | `Refund` model; pure `refund_preview` and `refund_booking`, `refund_all_for_party`. | Guest cancel, % of **ticket** refunded: flexible 100/100/50, moderate 100/50/0, strict 50/0/0 for 72h+, 24-72h, under 24h (72h and 24h belong to the better window). Platform fee is never refunded on guest cancel. Host cancel: 100% of ticket and fee. After start: 0. Unpaid bookings: nothing to refund. Unique (booking, reason) makes a repeat call return the same refund. | every cell of the matrix, both boundaries, host cancel, double call, unpaid booking | Table in the docx matches the tests |
| **C8 Payouts** | `Payout` model; `workers/payouts.py` runs every 5 min. | For parties `completed` with `end_at + 24h <= now`: if any report is `open` -> row `paused`, else compute host net and mark `released`. Net per booking = kept ticket - commission on the kept part (confirm with the team: partial-refund rule). Unique(party_id) makes reruns safe. | open report pauses, closing it releases next run, partial refund maths, replay safe | Payout appears only after the delay |
| **C9 Notifications** | `Notification` model; real `send_notification`; kind -> title/body templates in one dict; `GET /me/notifications` (cursor), `POST /me/notifications/read`; `workers/reminders.py` (24 h before start; rating request 2 h after end). Web: bell with 30 s polling. | Email/SMS are logged only. Kinds: booking_confirmed, booking_request, request_approved, request_rejected, booking_cancelled, party_reminder, rating_request, listing_approved, listing_rejected. | row is created in the caller's transaction and rolled back with it | Bell shows a booking confirmation |
| **C10 Admin: listings** | `AuditLog`, `write_audit()`. `routers/admin.py`: `GET /admin/parties?status=in_review`, approve and reject (reason required) via A's `set_status`; permit download. Web `/admin` queue with listing preview. `create_admin` script. | Everything under `/admin` needs role admin and is audited. Optional later: TOTP 2FA with `pyotp` (free). | non-admin 403, every action writes an audit row | A first-time host's listing goes live after approval |
| **C11 Admin: people and money** | `/admin/users` (search, suspend, unsuspend), `/admin/reports` (resolve with notes), `/admin/bookings/{id}/refund`, `/admin/payouts`, `/admin/audit`. | Suspending sets `profiles.status`, which blocks login, booking and hosting at once. A suspended host's listings drop out of the feed (B's feed query joins on `active`). | suspended user cannot book, host or sign in | Report resolution releases a paused payout |
| **C12 Quality and bug-bash** | CI stays green; coverage report; README; seed and bug-bash checklist; cross-area review rota. | Lead the final test run: 50 parallel bookings, every flow on 5+ phones. | the launch-gate list in the overview | All gates pass |

---

## 5. Dev A steps (host side)
| Step | Build | Rules and details | Tests | Done when |
|---|---|---|---|---|
| **A1 Models and rules** | `Party`, `PartyPrivate`, `PartyPhoto`, `TicketTier` with CHECK constraints. `services/party_rules.py` (pure): `is_first_time_host`, `capacity_cap`, `min_age_for(alcohol_policy)`, `locked_fields`. | First-time host = no party of theirs ever `live` or `completed`; capacity cap 30 then. Min age: no alcohol 18, BYOB 21, served or licensed 25 (from `settings`). | unit tests for each rule | Tables created; rules pass |
| **A2 Draft CRUD** | `routers/host_parties.py`: create, list (cursor), get, patch, delete (draft only). Draft schemas accept partial data; only the title is required. | Another user's party -> 404. Host with 3+ strikes cannot create. | ownership, delete only draft, strikes block | Host creates and edits a draft by API |
| **A3 Ticket tiers** | Tier endpoints under `/host/parties/{id}/tiers`. | Free tier allowed; sum of quantities <= capacity; tiers with sales cannot be deleted or have quantity below `sold + held`, nor change price. | sum rule, free, lock after a sale | Rules reject bad edits |
| **A4 Submit validation** | `PartySubmit` model and `validate_for_submit()` returning `fields` errors. | Title <= 60, description 100-1000, 1-5 vibe tags from a fixed list, end after start, start at least 2 h ahead, 1-8 photos, 1+ tier, area label, venue type; served alcohol needs a permit and age >= 25; first-time cap. Warn (not block) if ending after 1 AM. | each rule has a failing case with the right field name | Incomplete listing returns field-level errors |
| **A5 Photos and permit** | `Storage` interface + `LocalStorage` (`uploads/public`, `uploads/private`); multipart upload, reorder, delete; permit upload to private. | Sniff magic bytes (JPEG, PNG, WebP), max 5 MB, re-encode with Pillow (strips EXIF GPS), resize to 1600 px, max 8. Public files served at `/media`; permits only through the admin endpoint. | 9th photo rejected, renamed text file rejected, EXIF removed, permit not reachable publicly | Uploaded photos show on the draft |
| **A6 Wizard UI** | `/host`, `/host/new`, `/host/p/:id/edit`; six steps, progress bar, debounced autosave per step, live preview with B's `PartyCard`, sticky bottom bar. | Zod schema mirrors `PartySubmit`; server errors map onto fields. | vitest for the Zod schema | A host completes all six steps on a 360 px screen |
| **A7 Submit and status machine** | `services/parties.py` `set_status` with a transition table (draft -> in_review or live; in_review -> live or rejected; rejected -> draft; live -> cancelled or completed); `POST /host/parties/{id}/submit` makes a slug (`title-slug` + 4 random chars, unique). | First-time host or served alcohol -> `in_review`, else `live` with `published_at`. Notify host on approve or reject. | each allowed and forbidden transition | A trusted host goes live instantly |
| **A8 Host dashboard** | `GET /host/dashboard`: parties, seats sold / capacity, gross, expected payout (via `quote`), strikes, payout status. Screen `/host`. | Numbers come from bookings and payments, not counters. | numbers match test bookings | Dashboard matches the DB |
| **A9 Guest list** | `GET /host/parties/{id}/guests`; approve and reject endpoints call B's functions; screen with 10 s polling. | Only that party's host. Guest rows show first name, photo, age range, status; never phone or full name. | other host gets 404; approve moves request to `pending_payment` | A request-mode booking can be approved |
| **A10 Check-in** | `POST /host/checkin {token}`; scanner page `/host/p/:id/scan` using `html5-qrcode` behind `lib/native.ts`; manual search; success and failure feedback. | Verify the token HMAC, find the booking, party host must be the caller (else 404). Atomic `UPDATE ... SET status='checked_in' WHERE id=? AND status='confirmed'`; zero rows -> `already_checked_in` or `not_confirmed`. Allowed from 2 h before start to the end time. | reused token rejected, other host's ticket rejected, forged token, outside window | Second scan of the same QR fails |
| **A11 Host cancel, strikes, completion job** | `POST /host/parties/{id}/cancel`: for each active booking call B's `cancel_booking` and `refund_all_for_party`; party `cancelled`; `strikes += 1`; at 3 the host is blocked from creating or submitting. `workers/party_lifecycle.py` marks `live` parties past `end_at` as `completed` and their `confirmed` bookings as `completed`. | Guests are notified. A no-show is a `completed` booking with no `checked_in_at`. | all guests refunded, strike counted, block at 3, job idempotent | Host cancel refunds everyone in a test |
| **A12 Share link and story card** | `GET /parties/{slug}/story.png` drawn with Pillow (title, date, area, seats left) using a bundled open-licence font; Share button via Web Share API with copy-link fallback. | Card contains no address. | image has expected size, no address text | Host shares a story image |
| **A13 Reviews and reports** | `Review`, `Report` models; `POST /reviews`, `POST /reports`; review and report sheets. | Reviews only after the party ends; guest-to-host needs a `checked_in` booking; host-to-guest needs that guest checked in; one per author, party and subject (the DB enforces it). Updates `rating_avg/count` in the same transaction. A report during a live party sets `urgent`. | duplicate review rejected, before-party review rejected, non-attendee rejected | Ratings show on profiles |

---

## 6. Dev B steps (guest side)
| Step | Build | Rules and details | Tests | Done when |
|---|---|---|---|---|
| **B1 Design system** | Tailwind v4 `@theme` tokens for the beige/black light and dark themes from the docx; `@fontsource` Fraunces and Inter; components `Button, Chip (outlined), Card, Input, Sheet, Tabs, Skeleton, Toast`; layout with bottom tab bar (mobile) and top nav (desktop); safe-area padding; **`PartyCard` published first** with its props typed. | Components use tokens only, never raw hex. Tap targets 44 px+. | vitest checks every token text/background pair meets 4.5:1 contrast | A showcase page renders in light and dark |
| **B2 Seed data** | `app/scripts/seed.py`: 30 live parties across areas, 8 hosts, tiers, generated placeholder photos (Pillow gradients, no stock), some bookings; deterministic, known passwords. | Idempotent: running twice does not duplicate. | seed runs on an empty DB | The feed has data for everyone |
| **B3 Feed API** | `GET /parties`: `when` (`tonight|weekend|next_week` in IST via `core/timewin.py`), area, vibe, size, max_price, alcohol, cursor, limit. Returns card data: cover, host summary, tags, area, start, price_from, seats_left, `sold_out`. | Only `live`, in the future, host `active`. Keyset on `(start_at, id)`. `seats_left` from tiers. | each filter, stable pagination when rows are added, suspended host hidden; 5,000 seeded rows stay fast | Query plan uses the index |
| **B4 Feed UI** | `/`: tabs, filter chips, infinite scroll (`useInfiniteQuery`), skeletons, empty state. | Cards are tap targets, photo edge to edge, seats-left bar. | vitest for filter-to-query mapping | Smooth on a mid-range phone |
| **B5 Party page** | `GET /parties/{slug}` (no address), `/p/:slug`: gallery, vibe, description, host profile, tiers, rules, refund policy text, sticky Book button. | Button states: sign in, verify, underage, own party, sold out, sale ended. | API never returns the address | Page matches the docx |
| **B6 Attendees** | `GET /parties/{id}/attendees` (signed in) and avatar row. | Confirmed and checked-in only; first name, photo, age range, interests; limit 12; quantity 1 shows "coming solo". | no phone or full name in payload | Avatars show on the page |
| **B7 Booking core** | `Booking`, `Waitlist` models. `services/bookings.py` with the functions in section 3. `POST /bookings`. `workers/holds.py` every 30 s. | Checks: party live and in the future, caller is not the host, caller passes `age_gate`, no other active booking for this party, quantity 1-4 (confirm limit). **Hold = one statement:** `UPDATE ticket_tiers SET held = held + :n WHERE id = :id AND sold + held + :n <= quantity`; zero rows -> 409 `sold_out`. Price via C's `quote`, stored on the booking. Free tier -> confirm immediately. Expiry: `UPDATE bookings SET status='expired' WHERE id=? AND status='pending_payment'`, rowcount 1 -> release `held`. | **50 parallel requests never oversell**; hold expires after 10 minutes (frozen clock); expiry job is idempotent; request mode does not hold | Overselling test passes |
| **B8 Checkout** | `GET /me/bookings/{id}`, `POST /bookings/{id}/pay` (calls `start_payment`); `/p/:slug/book`: tier, quantity, price breakdown from the API, hold countdown from the server's `hold_expires_at`, mock pay sheet (dev), polling until `confirmed`. | The page never marks anything paid; only the webhook does. | confirmed after mock payment; failed payment leaves the hold to expire | End-to-end mock booking |
| **B9 My tickets** | `GET /me/bookings` (cursor, upcoming and past), detail with QR token (`services/tickets.py`), address via A's `address_for`, host phone for confirmed guests only; `/tickets` screen with `qrcode`. | Address and host phone only when `confirmed` or `checked_in`. | non-confirmed user gets no address | Ticket shows address and QR |
| **B10 Guest cancel** | `GET /me/bookings/{id}/cancel-preview` (C's `refund_preview`), `POST /me/bookings/{id}/cancel`; UI shows the refund before confirming. | Allowed from `requested`, `pending_payment`, `confirmed`; frees seats; offers the waitlist. | refund matches policy; seats released | Cancel returns the seat |
| **B11 Waitlist** | `POST /parties/{id}/waitlist`; `offer_next(session, tier_id)` after cancel or expiry. | First waiting entry whose quantity fits gets a 30-minute held booking and a notification; unclaimed offers expire and move on. | order respected, expired offer passes to next | Freed seat goes to the right person |
| **B12 Live seats and PWA** | `useSeatsLeft` polling (5 s, paused when the tab is hidden); `vite-plugin-pwa` manifest and icons; cache tickets for offline viewing; audit of empty, loading and error states. | | Lighthouse PWA check passes | Installable; ticket opens offline |
| **B13 Legal pages and settings** | Static pages: terms, privacy, community guidelines, refund policy (clearly marked as templates, not legal advice); settings and logout. | | | Pages linked from the footer |

---

## 7. Schedule (four sprints; each ends with a demo)
| Sprint | Demo | C | A | B |
|---|---|---|---|---|
| 1 (weeks 1-2) | Sign up, log in, host saves a draft, feed shows seeded parties | F1-F7 (days 1-3), C1, C2, C3 | A1, A2, A3 | B1, B2, B3, B4 |
| 2 (weeks 3-4) | Host submits, admin approves, listing is in the feed, party page works | C4, C5 (needs B7 stub), C10 | A4, A5, A6, A7 | B5, B6, B7 |
| 3 (weeks 5-6) | Mock-paid booking gives a QR ticket and the host scans it | C6, C7, C9 | A8, A9, A10 | B8, B9, B10 |
| 4 (weeks 7-8) | Cancel and refund, payout, reviews and reports, admin panel, polish | C8, C11, C12 | A11, A12, A13 | B11, B12, B13 |

Last 3 days: stop features, bug bash, fix.

## 8. Launch-gate tests (must all pass)
| Test | Owner |
|---|---|
| 50 parallel bookings never oversell; hold expires after 10 min; waitlist order | B |
| Address hidden until booking confirmed; first-time cap 30; edits locked after sales | A |
| Reused or forged QR rejected; other host cannot scan | A |
| Webhook replay no-op; bad signature rejected; amount mismatch rejected | C |
| Every refund matrix cell and boundary | C |
| Payout held while a report is open; replay safe | C |
| Under-18 blocked; non-admin blocked from admin; suspended user cannot book, host or sign in | C |
| Public profile exposes only the allowed fields | C |

## 9. Risks and what we do about them
| Risk | Mitigation |
|---|---|
| SQLite write contention in the 50-parallel test | `BEGIN IMMEDIATE` recipe (F1) and write-first SQL in B7; if it still fails, switch the URL to a local Postgres from Homebrew (same code, still free) |
| Three people changing the same files | Auto-mounted routers, routes and models; CODEOWNERS; small PRs |
| Blocked waiting for another area | Stubs first (section 3); `auth(user)` harness until login lands |
| No RLS safety net | Every permission rule has a test that attacks it as another user |
| Mock behaviour hides real-provider quirks | Keep the adapters thin; later, run the same tests against the real provider's sandbox |

## 10. Decisions to settle before coding
1. SQLite or local Postgres for development (SQLite recommended).
2. Booking quantity limit per booking (proposed 1-4).
3. Partial-refund payout rule (proposed: host keeps the unrefunded ticket part minus commission on it; guest fee not refunded).
4. Allow "served alcohol" parties at all? If not, drop the permit upload (A5) and the age rule for served.
5. Approve the enum changes in section 2 (`requested`, `rejected`, derived `sold_out`, no `qr_token_hash`).
