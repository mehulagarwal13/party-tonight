# Project Party: solo build plan (end to end, zero cost)

> **Status:** S1, S2 and S3 are done. From S4 onward the work is split between three people: see `PLAN-SPLIT.md`
> and `DEV-A-PLATFORM-PLAN.md`, `DEV-B-GUEST-PLAN.md`, `DEV-C-HOST-PLAN.md`. This file stays as the master slice list.

One developer, whole product, no paid service, no Docker. This replaces the three-person split.
Product scope is still "Project Party Product & Implementation Plan 1.docx"; the table list, rules and refund matrix in
`PLAN-3-FRIENDS-IMPLEMENTATION.md` (sections 2, 4, 5, 6) stay valid as reference. Only the team contracts are dropped.

## 1. How we build (the method)
- **Walking skeleton first.** Get one party through its whole life (list, see, book, pay, ticket, scan) in ugly-but-working form, then widen. You always have something that runs and can be demoed.
- **One vertical slice at a time.** A slice = model + service rules + API + tests + screen. Never a layer on its own. Check in after each slice.
- **Stack, all free:** React + TS + Vite + Tailwind; FastAPI + SQLAlchemy async; SQLite (Postgres by changing one URL); own auth (argon2 + JWT); local file storage; in-process jobs; mock payment gateway; console OTP; in-app notifications.
- **Money, seats, permissions only on the server.** Seat holds are one atomic `UPDATE ... WHERE sold + held + n <= quantity`; payments are confirmed only by the signed webhook; address visibility is decided in one function.
- **Git:** one branch per slice (`slice/04-booking`), CI green, squash-merge to `main`, tag at each milestone. Run `/code-review` on your own diff before merging.
- **Tests that matter** are written with the slice, not later (list in section 5).

## 2. What already exists (uncommitted on `dev-c`)
Done and tested (48 API tests): SQLite-first DB layer, UTC datetimes, frozen clock, commit-on-success sessions, job runner, storage/OTP/payment adapter interfaces, shared enums, `Entity` base, test harness with `make_user`/`auth`, our own register/login/refresh/logout with rate limits, `/media`, OpenAPI type generation, web scaffold with CI, README.
Housekeeping before S1: commit this, and decide where the code lives (section 7).

## 3. Phase A: walking skeleton (one party, whole journey)
| Slice | Days | Build | Done when (demo) |
|---|---|---|---|
| **S1 Accounts and shell** | 4 | API: `GET/PATCH /me`, `GET /u/{username}` (safe fields only: username, first name, photo, age range, interests, rating). Web: replace the Supabase client with our token client (stored tokens, single-flight refresh, 401 handling), remove Supabase deps and CI env; colour tokens (beige/black, light and dark) in Tailwind, `@fontsource` fonts, base components (Button, Input, Chip, Card, Sheet, Skeleton, Toast), layout with bottom tab bar and safe-area; login, register, profile view and edit screens. | Sign up, edit profile, reload and stay signed in, sign out, at 360 px |
| **S2 Minimal host listing** | 4 | Models `Party`, `PartyPrivate`, `PartyPhoto`, `TicketTier`; rules module; host endpoints: create and patch draft, tiers, photo upload (Pillow: sniff type, strip EXIF, resize), submit; `make_admin` script and `POST /admin/parties/{id}/approve`; web: three-step form (basics, place, tickets and photo) and `/host` list. | A signed-in user lists a party with a photo and tiers; admin approves it |
| **S3 Discover** | 4 | Seed script (30 parties, generated photos); `GET /parties` with `when`, area, vibe, price, cursor pagination and indexes; `GET /parties/{slug}` (never the address); feed screen with tabs, chips, infinite scroll, skeletons; party page with sticky Book button. | The feed shows live parties; filters work; party page shows tiers and seats left |
| **S4 Book, pay (mock), ticket** | 6 | `Booking` model; `create_booking` with atomic hold and 10-minute expiry job; `MockGateway`, signed `POST /webhooks/payments`, idempotency table, dev "pay" endpoint; `confirm_booking`; simple `quote`; checkout screen with hold timer; My tickets with QR and address (via `address_for`). | Guest books, "pays", sees a QR ticket and the address |
| **S5 Check-in** | 2 | `POST /host/checkin` (HMAC token, atomic status change, host-only), scanner page with `html5-qrcode` behind `lib/native.ts`, manual search, read-only guest list. | Host scans a ticket; a second scan fails |
**Milestone M1 (about 20 days):** the full journey works end to end. Tag `v0.1.0`.

## 4. Phase B and C: complete the product
| Slice | Days | Build | Done when |
|---|---|---|---|
| **S6 Full listing wizard** | 6 | All six steps and fields; submit validation with field-level errors; first-time cap 30; alcohol and minimum-age rules; edit locks once tickets sell; autosave drafts; live preview; house rules and declarations; slug; status machine (draft, in_review, live, rejected, cancelled, completed) with reject and resubmit; share link. | Incomplete listing returns field errors; locked fields reject edits |
| **S7 Verification, host unlock, admin** | 5 | Declared DOB + admin approval; real `require_verified` and age gate; mock phone OTP (console); host onboarding with payout handle and agreement; admin: review queue with preview, users, suspend and unsuspend, audit log; optional TOTP 2FA. | Unverified users cannot book or host; every admin action is logged |
| **S8 Request-to-join and guests** | 3 | Request mode; approve and reject; 2-hour payment window; host guest list UI; attendee avatars (safe fields) on the party page. | A request is approved, paid and checked in |
| **S9 Pricing, refunds, cancellation** | 6 | `settings` table; full `quote`; refund engine for every policy and timing; guest cancel with refund preview; host cancel with refund-all and strikes (3 blocks hosting); party completion job. | Every refund matrix cell has a test; host cancel refunds everyone |
| **S10 Waitlist** | 2 | Join waitlist; offer freed seats in order with an expiring hold. | Order respected; expired offer passes on |
| **S11 Payouts, reviews, reports** | 5 | Payout job (24 h after end, paused by an open report, idempotent); two-way reviews and rating updates; reports with urgent flag; admin pages for reports, refunds, payouts. | Open report holds the payout; duplicate review rejected |
| **S12 Notifications** | 3 | `notifications` table, templates, bell screen, reminder (24 h before) and rating-request jobs; hook into booking, request, cancel and review flows. | Bell shows each event |
**Milestone M2 (about 44 days):** feature complete. Tag `v0.2.0`.

## 5. Phase D: polish and hardening
| Slice | Days | Build |
|---|---|---|
| **S13 Polish** | 4 | Live seats-left (polling), PWA install and offline ticket view, story-card image, legal page templates, empty/loading/error states, accessibility and contrast pass. |
| **S14 Hardening** | 4 | Load tests (50 parallel bookings, feed over 5,000 rows); security checklist (auth, uploads, rate limits, CORS, headers, secrets); Alembic baseline and backup note; bug bash on 360 px and a cheap Android size; production run notes. |
**Milestone M3 (about 52 focused days, roughly 10 to 12 weeks):** ready to demo and to pilot. Tag `v1.0.0`.

Launch-gate tests (all must pass): no overselling under 50 parallel bookings; hold expires after 10 minutes; address hidden until confirmed; reused or forged QR rejected; webhook replay a no-op and bad signature rejected; every refund cell and boundary; payout held while a report is open; under-18 blocked; non-admin blocked; suspended user cannot sign in, book or host; public profile exposes only safe fields.

## 6. Risks
| Risk | Mitigation |
|---|---|
| Scope is large for one person | Phase A first so there is always a working product; cut S10, S12 or S13 before cutting quality |
| SQLite under heavy parallel writes | `BEGIN IMMEDIATE` already in and tested; fallback is local Postgres by changing the URL |
| Mock services hide real-provider quirks | Keep adapters thin; run the same tests against a real sandbox later |
| No database-level row security | Every permission rule has a test that attacks it as another user |
| Models change often early on | Tables are created at dev startup; delete `dev.db` after model edits; Alembic added in S14 |

## 7. Decisions (defaults I will assume unless you say otherwise)
1. **Where does the code live?** Default: keep working locally on this repo, no pushes until you say. Alternative: a new repo of your own.
2. **Branch:** default: rename work to `main` of that repo, slice branches off it. (Today you are on `dev-c` inside Kashvi's repo.)
3. **Served alcohol:** default: not supported at launch (no permit upload; options are none, BYOB, licensed venue). Cuts S6 and S7 scope and legal risk.
4. **Booking quantity:** 1 to 4 per booking.
5. **Partial refund and payout:** the host keeps the unrefunded part of the ticket minus our commission on it; the guest fee is not refunded on guest cancel.
6. **Login:** email and password, with a mock phone OTP step in S7.

## 8. Next step
Commit the foundation, then start **S1 Accounts and shell**.
