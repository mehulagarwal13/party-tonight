# Project Party: zero-cost build plan for three friends

Goal: build the whole product by writing code only. No paid service, no account that needs a card, no Docker.
Everything that normally costs money (payments, KYC, SMS, hosting) is replaced by a free stand-in written in code,
behind a small interface, so a real service can be plugged in later by writing one file.

Product scope comes from "Project Party Product & Implementation Plan 1.docx" (host lists a party, guest books a seat,
QR check-in, admin review, ratings and reports). This plan only changes how we build it.

## 1. What we use (all free)
| Need | Free choice | Notes |
|---|---|---|
| Frontend | React + TypeScript + Vite + Tailwind, React Router, TanStack Query | Static build; already scaffolded in `web/` |
| Backend | FastAPI + Pydantic v2 + SQLAlchemy 2.0 async | Already scaffolded in `api/` (errors, health, router auto-mount) |
| Database | SQLite via `aiosqlite` for development; same code runs on Postgres by changing one URL | No install, no Docker |
| Auth | Our own: email/phone + password (argon2), JWT access + refresh tokens | Replaces Supabase Auth |
| Phone OTP | `OtpSender` interface; `ConsoleSender` prints the code in the server log | Real SMS provider later |
| File storage | Local `api/uploads/` served by the API, behind a `Storage` interface | Photos and permits |
| Background jobs | In-process asyncio loop started in the app lifespan | Expire holds, release payouts. No Redis |
| Live seats-left | Polling every few seconds (SSE later) | No realtime service |
| Payments | `PaymentGateway` interface + `MockGateway` + dev page to "pay" or "fail" | Real Razorpay later |
| Verification (KYC) | `VerificationProvider` interface + manual admin approval of declared date of birth | Real KYC later |
| Notifications | In-app `notifications` table and a bell screen; email/SMS only print to the log | Real senders later |
| Maps | Free text area label + optional OpenStreetMap link | No Google Maps |
| QR | `qrcode` (make) and `html5-qrcode` (scan), both free | |
| Tests and CI | pytest, vitest, ruff, mypy, eslint, GitHub Actions | |

**Left out on purpose (costs money or is not code):** real payments and payouts, KYC provider, SMS/WhatsApp/email
sending, Supabase/Vercel/Render hosting, Redis, Sentry/PostHog, Google Maps, domain, company registration, GST and
legal paperwork, recruiting beta hosts.

**Trade-offs we accept**
- No database-level RLS on SQLite, so every permission is enforced in the API service layer and covered by tests.
- Seat booking cannot rely on `SELECT ... FOR UPDATE` on SQLite. We use one atomic statement instead:
  `UPDATE ticket_tiers SET held = held + :n WHERE id = :id AND sold + held + :n <= quantity`; zero rows updated means sold out.
  That is safe under parallel requests on SQLite and on Postgres.
- Schema comes from SQLAlchemy models (`create_all`) plus a seed script while there is no real data; we can reset the DB freely.
  Add Alembic once, before the first real deployment.

## 2. Who builds what
Three areas, each owned end to end (tables, endpoints, jobs, screens, tests). Suggested: Kashvi = A, Bhawna = B, you = C.

| | **A. Host side** | **B. Guest side** | **C. Platform, trust and money** |
|---|---|---|---|
| Mission | A host lists a party in 10 minutes and runs the night | A guest finds a party and books in a minute | Everyone is signed in safely, money is always correct |
| Tables | parties, party_private, party_photos, ticket_tiers | bookings, waitlist | users, profiles, otp_codes, verifications, payments, refunds, ledger, payouts, notifications, audit_logs, webhook_events |
| Reviews/reports | reviews, reports (host rates guests, reports) | | |

| # | A. Host side | B. Guest side | C. Platform, trust and money |
|---|---|---|---|
| 1 | Models: parties, tiers, photos, private address | Design system: colour tokens, layout, bottom nav, party card | Auth: register, login, JWT access and refresh, password hashing |
| 2 | Draft CRUD API with ownership checks | Seed script with 30 realistic live parties (shared) | Test harness: client fixtures, factories, CI green |
| 3 | Ticket tier rules (free allowed, sum <= capacity, lock after sales) | Feed API: filters, cursor pagination, indexes | Phone OTP with `ConsoleSender`, rate limit |
| 4 | Field rules (first-time host cap 30, alcohol forces min age) | Feed screen: tabs, filter chips, cards | Profiles and public view (hides dob, full name); profile screens |
| 5 | Photo upload to local storage (types, size, 1-8, reorder) | Party page: gallery, tiers, rules, sticky Book button | Verification: declare DOB, admin approves; `require_verified` and age gate |
| 6 | Listing wizard UI, steps 1-6, autosave, 360px layout | Attendee preview (safe fields only) | `PaymentGateway` interface, `MockGateway`, signed webhook, idempotency table |
| 7 | Submit: validation, slug, first-time host to review | Bookings model and `hold_seats()` atomic hold + 10-minute expiry job | Pricing function (fees, commission) and settings |
| 8 | Host dashboard and sales stats | Mock checkout screen and 10-minute hold timer | Refund engine: every policy cell, host-cancel rule |
| 9 | Guest list, approve/reject (request mode) | `confirm_booking()`, My tickets, QR, address reveal | Payout ledger and release job (24 h, paused by open report) |
| 10 | Check-in API (reused QR rejected) and scanner page | Guest cancel flow (calls `refund_booking`) | Admin: review queue, approve/reject with reason, audit log |
| 11 | Host cancel and strikes (3 = suspended) | Waitlist: join, offer freed seat in order | Admin: users (suspend), refunds, payouts pages |
| 12 | Share link and story-card image | Live seats-left, empty/loading/error states, PWA install | In-app notifications and bell screen |
| 13 | Reviews and reports (API + sheets) | Legal pages (static text) | Cross-team: seed data, README setup, bug-bash lead |

Whoever finishes early takes the top card from the shared "Up next" list.

## 3. Seams (where one person's code calls another's)
Agree the name, inputs and outputs in a GitHub issue first. Build a stub, merge it, then the other side starts.
| Seam | Between | Contract |
|---|---|---|
| Booking status enum | all | `pending_payment, confirmed, checked_in, completed, expired, cancelled_by_guest, cancelled_by_host, refunded`; change only with all three approving |
| Seat counts | A and B | A owns the `ticket_tiers` columns; only B's `hold_seats()` changes `sold` and `held` |
| Payment confirmed | C to B | Gateway webhook (signed, idempotent) calls B's `confirm_booking()` |
| Request-to-join | A to B | A's approve calls B's `hold_seats()` and creates the payment link |
| Check-in | A and B | A's scanner endpoint checks B's `qr_token_hash` and sets `checked_in` |
| Cancel and refund | A, B to C | Both call C's `refund_booking(session, booking_id, reason)`; nobody refunds directly |
| Verification gate | C to A, B | Booking and host onboarding use C's `require_verified` dependency |
| Design system | B to A, C | B owns `web/src/components/ui` and colour tokens; others change them by small PR |

Already in the repo (reusable): API skeleton, error shape, router and route auto-mounting, JWT dependency shape,
seam stubs, web scaffold, CI. The Supabase JWKS check in `core/security.py` is replaced by our own token check (C step 1).

## 4. Sprints (four, two weeks each; adjust to your free time)
| Sprint | Goal (what you can demo) | A | B | C |
|---|---|---|---|---|
| 1 | Sign up, log in, host saves a draft, feed shows seeded parties | 1-3 | 1-3 | 1-4 |
| 2 | Host submits, admin approves, listing appears in feed; guest sees party page | 4-7 | 4-7 | 5-7 |
| 3 | Mock-paid booking gives a QR ticket; host scans it | 8-10 | 8-9 | 8-10 |
| 4 | Cancel and refund, payout ledger, reviews and reports, admin panel, polish | 11-13 | 10-12 | 11-13 |

Last 3 days of sprint 4: stop features, run the bug bash, fix what breaks.

## 5. Tests that must pass before we call it done
| Test | Owner |
|---|---|
| No overselling with 50 parallel booking requests; holds expire after 10 minutes; waitlist order respected | B |
| Another user cannot read an address until booking is confirmed; first-time host capped at 30; edits locked after sales | A |
| Reused QR rejected at check-in; only the party's host can scan | A |
| Webhook replay is a no-op; bad signature rejected | C |
| Refund amount correct for every policy and timing cell | C |
| Payout stays held while a report is open; replay is safe | C |
| Under-18 blocked; non-admin cannot reach admin endpoints; suspended user cannot book or host | C |

## 6. Working rules
- One private GitHub repo; `main` always works; every change is a pull request reviewed by someone else; keep PRs under about 400 lines.
- Each PR carries its endpoint, tests and screen. Branch names `feat/...`, `fix/...`.
- CODEOWNERS maps folders to owners (already in the repo).
- Types for the frontend are generated from the API's OpenAPI schema in the same PR that changes an endpoint.
- Money is integers in paise. Fees and refund amounts are computed only on the server; the frontend shows what the API returns.
- Mobile first (360 px wide), safe-area aware, so the app can be wrapped later with Capacitor.
- Every adapter (payments, OTP, storage, verification) has one interface and one free implementation; the real one is added later without changing callers.
- Short daily check-in in the group chat; reviews within one working day.

## 7. When you want to go live later (this is where cost appears)
Not part of this plan; listed so nothing surprises you: hosting for the API and web, a Postgres database, Razorpay (and its
marketplace approval), an SMS/WhatsApp/email provider, a KYC provider, company registration and GST, legal documents.
Each plugs in behind an interface above.

## 8. Decisions needed
1. **Database for development:** SQLite (zero setup, recommended) or a local Postgres through Homebrew?
2. **Login method:** email + password with a mock phone OTP (recommended), or phone OTP only?
3. **Who takes A, B and C?** The table assumes Kashvi, Bhawna and you.
