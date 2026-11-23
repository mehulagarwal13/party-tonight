# Dev C plan: platform, trust and money

Branch: `dev-c`. Spec: "Project Party Product & Implementation Plan" (team split, sprint plan, GitHub workflow).
Each step = one small PR with its own migration, endpoint, tests and screen. "Done when" is the acceptance test.
Status column: todo unless noted. S = sprint (2 weeks each).

**Why C goes first:** JWT, error format, CI, environments and router wiring are what Dev A and Dev B build on. Sprint 1 steps C1, C2, C6, C7 are the critical path. Aim to merge them in the first 3 to 4 days, then do the rest of the sprint.

## Start now: lead-time items (no code needed, they gate later sprints)
| Item | Gates | Action |
|---|---|---|
| Razorpay Route (marketplace) approval | C17 payouts, whole S3 | Apply this week; they review the business model |
| SMS OTP for India (DLT registration, sender id, templates) | C9 login | Pick provider (MSG91 via Supabase "send SMS" hook, or another) and start DLT; dev uses Supabase test numbers meanwhile |
| KYC provider (HyperVerge / IDfy / Signzy) | C10 | Compare price and DigiLocker support; get sandbox keys |
| WhatsApp template approval | C21 | Submit templates once copy is written |
| Legal docs, grievance officer | launch | Lawyer + CA, in parallel |

## Step 0: shared base
| | |
|---|---|
| Do | Confirm `main` exists on GitHub (create from `dev-b` if not); branch protection: PR required, 1 review, CI green; CODEOWNERS (C owns `.github/`, `routers/webhooks`, `routers/admin`, `services/payments`, `features/profile`, `features/admin`) |
| Done when | A test PR to `main` is blocked until review and CI pass |

## Sprint 1: foundation, a user can sign in
| # | Step | Deliverables | Done when |
|---|---|---|---|
| C1 | API skeleton | `pyproject` deps, `core/config.py` (env settings), async SQLAlchemy session (`core/db.py`), errors as `{code,message,request_id}`, `/health`, `/ready`, **router auto-discovery** so nobody edits `main.py` again | tests pass; `/ready` OK against local DB |
| C2 | CI | `api.yml` (ruff, format, mypy, pytest) and `web.yml` (eslint, tsc, vitest, build); each runs only for its folder | green run on a PR |
| C3 | Web scaffold | Vite + React + TS + Tailwind, `lib/api.ts` (base URL from env, attaches JWT), `lib/supabase.ts`, route auto-discovery via `import.meta.glob`, `lib/native.ts` stub (camera/QR). Colour tokens stay with Dev B | `npm run build` static output; a new route file needs no shared edit |
| C4 | Environments | Supabase CLI local; staging Supabase (Mumbai); `.env.example` for `api/` and `web/`; staging API deploy (Render/Railway); Vercel preview for web | `supabase db reset` works; merge to `main` deploys staging |
| C5 | `profiles` migration | table per spec, trigger creates a row on signup, RLS, **public view** (username, first name, photo, age range, interests, rating only) | signup makes a profile; test shows `dob`/`full_name` unreadable by others |
| C6 | JWT verification | `get_current_user` (ES256 via JWKS, cached), `require_role("admin")` from `app_metadata.role`, 401/503 errors | token tests pass (valid, expired, bad sig, wrong audience, JWKS down) |
| C7 | Seam stubs | `services/`: `require_verified()`, `refund_booking()`, `send_notification()` with type hints + docstrings; one GitHub issue per seam agreed with A and B | stubs on `main`; A and B can import them |
| C8 | API types | `npm run gen:api` (openapi-typescript) into `web/src/types/api.ts`; CI fails on drift | changing a schema breaks `tsc` until regenerated |
| C9 | Phone OTP + profile | `/login` (phone, OTP), `GET/PATCH /me`, `/u/:username`, profile edit; session storage that works inside Capacitor; 360px layout | sign in with a real number on staging; Dev A's host sign-in uses it |

## Sprint 2: verified users, reviewed listings
| # | Step | Deliverables | Done when |
|---|---|---|---|
| C10 | KYC backend | `verifications` migration; provider adapter (one file: `start`, `parse_result`); `POST /verification/start`, `GET /verification/status`; `POST /webhooks/kyc` (signature check, idempotent); real `require_verified()` (verified + 18+, and min-age check helper for booking) | sandbox flow marks verified; replayed webhook is a no-op; under-18 rejected |
| C11 | `/verify` screen | selfie + ID via provider SDK or redirect, status polling, camera via `lib/native.ts` | works on a real phone |
| C12 | Audit + admin auth | `audit_logs` migration; `write_audit()` helper; admin needs 2FA (Supabase MFA, require `aal2`) | admin call without 2FA rejected; every admin write has a log row |
| C13 | Listing review queue | `GET /admin/parties`, approve/reject with reason, `/admin` queue page; status change goes through a function Dev A exposes | approve moves `in_review` -> `live`; logged |

## Sprint 3: a test-mode booking completes end to end
Needs Dev B's `bookings` table and statuses first.
| # | Step | Deliverables | Done when |
|---|---|---|---|
| C14 | Pricing + payments base | `settings` table (fee rates, no deploy to change); `pricing.py` pure function (ticket, guest fee, host commission, `commission_override` + expiry); `payments` migration; Razorpay client wrapper | the Rs 600 example gives 630 / 570 / 60; free tickets skip payment |
| C15 | Razorpay webhook | `POST /webhooks/razorpay`: raw-body signature, unique event id (idempotent), `payment.captured` -> mark payment, call B's `confirm_booking()`, create Route transfer **on hold**; handle failed, refund, transfer events. Pair with B | bad signature -> 400; same event 50x concurrently = one confirmation |
| C16 | Refunds | `refunds` migration; `refund_booking()` implements the policy matrix (flexible/moderate/strict x 72h/24h windows, host cancel, platform-fee rule); `refund_all_for_party()` for A's host cancel | tests cover every cell of the refund table; double call is safe |
| C17 | Route onboarding | `host_accounts` migration (+ `commission_override`, expiry); `POST /host/onboard` (PAN, UPI/bank, agreement); onboarding screens | test-mode linked account created |

## Sprint 4: payouts, safety, operations
| # | Step | Deliverables | Done when |
|---|---|---|---|
| C18 | Payouts | ARQ + Redis worker; `payouts` migration; job releases hold 24 h after `end_at` if no open report; idempotent | open report pauses it; replay is safe |
| C19 | Reports + reviews | `reports`, `reviews` migrations; `POST /reports`, `POST /reviews` (after party only, one per author/party/subject); rating averages; sheets; report during a live party alerts the admin | report pauses payout; duplicate review rejected |
| C20 | Admin panel | reports, users (suspend), refunds, payouts pages; audit log view; suspending a guest also blocks hosting and the reverse | suspended user cannot book or host |
| C21 | Notifications | `notifications` migration; real `send_notification()`: Resend email, MSG91 SMS/WhatsApp; booking, request, reminder, cancellation, rating-ask templates; reminder jobs | message sent in test mode for each template |
| C22 | Monitoring + prod | Sentry (api + web), PostHog, tag `vX.Y.Z` deploys production, secrets only in API env | an error shows in Sentry; tag deploys prod |

## Handoffs
| Dev C gives A / B | When |
|---|---|
| Router and route auto-discovery, error format, JWT dependency, `require_role`, CI, staging, seam stubs | S1, days 1-4 |
| Real `require_verified()` (B's booking, A's host onboarding) | S2 |
| `write_audit()` | S2 |
| Webhook -> `confirm_booking()`; `refund_booking()`, `refund_all_for_party()` | S3 |

| Dev C needs | From | When |
|---|---|---|
| Function to change party status (for review queue) | A | S2 start |
| `bookings` table, status enum, `confirm_booking()`, `hold_seats()` | B | S2 end |
| Host cancel calling `refund_all_for_party()` | A | S4 |

## Launch-gate tests C owns
Webhook idempotent · refund amounts match every policy cell · payout held while a report is open · other users cannot read `dob`/`full_name` · non-admin and non-2FA admin blocked · under-18 blocked · review only after the party.

## Sprint 1 day by day (10 working days)
| Days | Work | Why this order |
|---|---|---|
| 1 | Step 0, C1 (skeleton), start the lead-time applications | A and B need the API shape and error format first |
| 2 | C6 (JWT), C2 (CI) | Every later PR is checked by CI; every endpoint needs JWT |
| 3 | C7 (seam stubs + 3 GitHub issues), announce to A and B | Unblocks both without waiting for the real code |
| 4 | C4 (staging), C5 (`profiles` + RLS) | Needs a real Supabase to test RLS |
| 5 | C3 (web scaffold, agreed with B so tokens and scaffold do not collide) | B's design system lands on it |
| 6-7 | C9 backend: `/me`, OTP wiring with test numbers | Login works before the real SMS provider is ready |
| 8 | C9 screens, C8 (type generation) | Needs the endpoints to exist |
| 9 | Test on real phones, fix, write `docs` setup steps in README | Sprint goal: a host signs in and saves a draft |
| 10 | Buffer, review A's and B's PRs, sprint review | Reviews are part of C's job, not extra |

## Design decisions (the non-obvious parts, so we do not rediscover them mid-build)
**Database access.** Supabase's pooler runs in transaction mode, which breaks asyncpg's prepared-statement cache. Set `statement_cache_size=0` on the engine for the API. Use the direct connection only for migrations and the ARQ worker. Keep pool sizes small (the plan's hosting tiers have connection limits).

**Auth.** FastAPI verifies the Supabase JWT (ES256, JWKS cached, refetch once on an unknown `kid`). The admin role lives in `app_metadata.role`, which only the service role can set. Admin endpoints also require `aal == "aal2"` in the token (2FA done). Suspension is checked from `profiles.status` on each request, not from the token, so a ban applies at once.

**Webhooks (Razorpay and KYC), one pattern.**
1. Read the raw body, verify the signature, otherwise 400.
2. `INSERT INTO webhook_events (provider, event_id, ...) ON CONFLICT DO NOTHING`.
3. If nothing was inserted, it is a replay: return 200 and stop.
4. Otherwise process in the same transaction as the insert, then return 200.
One shared table and one helper serve both providers.

**Money.** Paise integers everywhere. `pricing.py` is a pure function; rates come from the `settings` table. The frontend only displays the breakdown the API returns. Refund amounts come from one pure function (`refund_amount(policy, hours_before, who_cancelled, ticket, fee)`) so the whole table is unit-testable without Razorpay.

**Idempotency keys.** `refunds` is unique on `(booking_id, kind)`; `payouts` is unique on `party_id`; `payments` is unique on `razorpay_payment_id`. A retry or a double click can never pay or refund twice.

**Notifications.** `send_notification()` inserts a row in `notifications` inside the caller's transaction; an ARQ worker sends it with retries. The message is not lost if the provider is down, and is not sent if the booking transaction rolls back. This is the whole design: one table, one worker.

**Rate limits.** `slowapi` + Redis on booking, report and verification-start endpoints. OTP limits come from Supabase; add a per-phone cap there.

**Migrations.** SQL files from the Supabase CLI, named with timestamps so three devs do not collide. Anything under `supabase/migrations/` needs two approvals, per the workflow.

## State machines
| Thing | States | Rule |
|---|---|---|
| Verification | `none` -> `pending` -> `verified` / `failed` / `expired` | Only the KYC webhook sets `verified`; we store the result and provider ref, never images |
| Payment | `created` -> `captured` / `failed` -> `refunded` | Written only by the webhook |
| Refund | `pending` -> `processed` / `failed` | Created by `refund_booking()`; final status from the webhook |
| Payout | `held` -> `released` / `paused` / `failed` | `paused` while any report on the party is open; the job re-checks each run |

## Risk register
| Risk | Effect | Mitigation |
|---|---|---|
| Razorpay Route not approved in time | Sprint 3 cannot pay hosts | Apply now; keep the code path behind a flag; fall back to manual payouts for the beta only if needed |
| India SMS DLT delay | No real OTP login | Use Supabase test numbers in dev and staging; start DLT on day 1 |
| A or B blocked on C's foundation | Whole team slows | Sprint 1 day-by-day above; stubs first |
| Webhook bug (double confirm or refund) | Real money lost | Idempotency table, unique keys, replay and 50-parallel tests before any live key |
| ID or permit data leak | Legal and trust damage | Never store ID images; private bucket; admin-only read; RLS tests in CI |
| Secrets in `web/` | Key leak | CI step that fails if a service key pattern appears under `web/` |
| Three devs edit shared files | Merge pain | Auto-discovery of routers and routes; CODEOWNERS; PRs under ~400 lines |

## Rules to verify before building (not assumed)
- Razorpay Route: how long a transfer can stay on hold, and how to release it by API.
- Supabase: whether the "send SMS" hook supports the chosen Indian provider and its template format.
- GST and any tax collected at source on our fee and on host payouts (ask the CA).

## Per-PR checklist (Definition of done)
- Migration, endpoint, tests, screen (if any) in one PR, under about 400 lines.
- Errors use `{code, message, request_id}`; inputs validated with Pydantic.
- Money, seats and permissions only on the server; no secrets under `web/`.
- RLS test for any new table; unique keys for anything that moves money.
- `npm run gen:api` run if an endpoint changed.
- Works at 360px and inside a Capacitor-style static build (no SSR, env-based API URL).
- Linked issue (`Closes #n`); reviewer from the other area.

## Decisions I need from you
1. ~~Who are Dev A and Dev B?~~ Settled: Kashvi is Dev A (GitHub `Kashwe`), Bhawna is Dev B (handle still needed for CODEOWNERS). Dev A's earlier plan items that belong to C (JWT, CI, Route onboarding, payouts, admin, notifications) are C's.
2. **SMS provider for OTP** (DLT registration is slow in India).
3. **KYC provider** (can wait until S2).
4. **Commission split** (guest fee vs host commission), needed for C14.
5. **Alcohol "served" at launch?** If no, the permit review path in the admin queue is not needed.
6. **Partial refunds and the host payout.** The docx does not say what the host receives when a guest cancels with a 50% refund. My proposal: the host keeps the unrefunded part of the ticket, minus our commission on that part, and the guest fee is not refunded. Confirm, because C16 and C18 depend on it.
