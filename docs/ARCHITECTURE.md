# Architecture

How Project Party is put together: the pieces, how a request flows through them, and where to add new code. For money in detail see `MONEY-FLOW.md`; for trust rules `TRUST-AND-FRAUD.md`; for running it `DEPLOY.md` and `OPERATIONS.md`.

## The system at a glance

```mermaid
flowchart LR
  subgraph Phone["Guest / host / admin"]
    PWA["Web app (PWA)<br/>React 19 + Vite<br/>web/"]
  end
  subgraph Server["One server (deploy/)"]
    NGINX["nginx<br/>TLS, static app,<br/>/api and /media proxy"]
    API["API process<br/>FastAPI + uvicorn<br/>RUN_JOBS=false"]
    WORKER["Worker process<br/>python -m app.workers<br/>15 scheduled jobs"]
    DB[("PostgreSQL<br/>(SQLite in dev)")]
    MEDIA[["uploads/<br/>photos, media"]]
  end
  subgraph Outside["Outside services (adapters/)"]
    RZP["Razorpay<br/>payments, refunds"]
    RZPX["RazorpayX / Route<br/>host payouts"]
    SMTP["SMTP email"]
    WP["Web Push"]
    WA["WhatsApp Cloud API"]
  end
  PWA -->|HTTPS JSON /api/v1| NGINX --> API
  NGINX --> MEDIA
  API --> DB
  WORKER --> DB
  API --> MEDIA
  RZP -->|signed webhook| NGINX
  API --> RZP
  WORKER --> RZPX & SMTP & WP & WA
```

- **One codebase, two processes.** The API answers requests. The worker runs the background jobs. Both import the same `app` package and share only the database. In dev, one uvicorn process does both (`RUN_JOBS` defaults to true).
- **Stateless API.** All state lives in the database and `uploads/`. The one exception is the rate limiter, which counts in memory (`core/ratelimit.py`): that is fine for one API process, and it needs a shared store before scaling out.
- **Outside services sit behind adapters.** Each has a fake or console version for dev and tests, chosen by settings, so the app runs fully offline.

## Repository

| Folder | What it is |
|---|---|
| `api/` | FastAPI backend, Alembic migrations, 980+ pytest tests |
| `web/` | React PWA (also the Capacitor app shell) |
| `e2e/` | Real-Chrome journeys with playwright-core (`guest-journey`, `platform-checks`, …) |
| `deploy/` | systemd units, nginx example, backup/restore scripts, production env example |
| `docs/` | Plans, money flow, trust, legal, operations, this file |
| `supabase/` | Legacy SQL from the first prototype; not used by the app |

## Backend layers (`api/app`)

```mermaid
flowchart TB
  R["routers/ (50 files)<br/>HTTP only: parse, auth, call a service"]
  S["services/ (69 files)<br/>business rules, queries, flush()"]
  M["models/ (37 files)<br/>SQLAlchemy tables"]
  SC["schemas/<br/>Pydantic in/out"]
  A["adapters/<br/>payments, payouts, email, push,<br/>WhatsApp, OTP, face, storage"]
  W["workers/ (15 jobs)<br/>own transaction each"]
  C["core/<br/>config, db, security, errors,<br/>clock, logging, rate limits"]
  R --> S --> M
  R -.-> SC
  S -.-> SC
  W --> S
  S --> A
  R & S & W -.-> C
```

**The rules every file follows:**

- **Routers stay thin.** A router checks who is calling (`AuthUser`, `OptionalUser`, `require_role`), validates the body with a schema, calls one service and returns a schema. Every `routers/*.py` that defines `router` is mounted under `/api/v1` automatically (`main.py`), so adding an endpoint never touches a shared file.
- **Services own the rules and only `flush()`.** The request's session commits once at the end (`core/db.py`). Raising `ApiError` rolls the whole request back, so a half-done booking can never be saved.
- **Time comes only from `core/clock.utcnow()`.** Tests freeze it.
- **Money is integer paise everywhere,** computed on the server only (`services/pricing.py`).
- **Models are auto-imported.** Every enum stored as a column has a CHECK constraint. Adding a value to one (for example a `NotificationKind`) needs a hand-written constraint swap in the migration (see `0022`, `0023`).
- **Migrations:** Alembic in `alembic/versions` (24 so far), checked by `alembic check` and run on deploy (`ExecStartPre`). The local `dev.db` is built by `create_schema` instead, so a new column needs adding to it by hand or a reseed.

### Main domains and their services

| Domain | Services | Notes |
|---|---|---|
| Accounts and identity | `auth`, `profiles`, `verification`, `face_verify`, `phone`, `consent`, `data_export` | JWT access + refresh tokens, argon2 passwords, face check + phone OTP before booking or hosting |
| Discovery | `discover`, `search`, `vibes`, `saved`, `story` | Feed is keyset-paginated on `(start_at, id)`; filters for date, area, vibe, price, size, alcohol, Superhost |
| Hosting | `parties`, `party_rules`, `cohosts`, `announcements`, `host_home`, `dashboard`, `insights`, `host_reports`, `scan_pass`, `checkin`, `guest_list` | Party state machine in `parties.set_status`; address is private until a booking is confirmed (`access.address_for`) |
| Booking | `bookings`, `guest_bookings`, `tickets`, `transfers`, `promotions`, `offers` | Seats are held for 10 minutes while paying; signed QR ticket tokens |
| Money | `pricing`, `payments`, `refunds`, `payouts`, `payout_transfer`, `ledger`, `receipts`, `disputes`, `admin_finance` | Escrow until the party ends; append-only double-entry ledger; see `MONEY-FLOW.md` |
| Trust and safety | `host_trust`, `reputation`, `reviews`, `blocks`, `access`, `audit` | New hosts are capped until they have qualifying parties; strikes for cancellations |
| Engagement | `points`, `point_ledger`, `point_goals`, `levels`, `seasons`, `superhost`, `follows`, `memories` | Guest levels, badges, quests, monthly city seasons; Superhost for hosts |
| Messaging and alerts | `notifications`, `mailer`, `push`, `whatsapp`, `messages`, `support` | One call, `send_notification`, writes the in-app alert and queues email, push and WhatsApp |
| Admin and ops | `admin_console`, `admin_ops`, `admin_bulk`, `flags`, `settings`, `funnel`, `metrics` | Fees and limits are editable at runtime (`settings.get_int`) |

### How one booking flows

```mermaid
sequenceDiagram
  participant G as Guest (web)
  participant API as API
  participant DB as Database
  participant RZ as Razorpay
  participant W as Worker
  G->>API: POST /bookings {tier, qty}
  API->>DB: hold seats 10 min, price from fees_for_host
  G->>API: POST /bookings/{id}/pay
  API->>RZ: create order
  G->>RZ: pays in Razorpay Checkout
  RZ-->>API: webhook payment.captured (signed)
  API->>DB: confirm booking, payment row, send_notification
  W->>G: email / push / WhatsApp ticket (outbox jobs)
  Note over W,DB: holds job frees unpaid seats, lifecycle job ends parties
  W->>DB: payouts job releases the host's share after the hold
  W->>RZ: transfers job sends it to the host's UPI (RazorpayX / Route)
```

Only the signed webhook confirms a payment; the browser's word is never trusted. The webhook, refunds, payouts and the ledger are all idempotent, so a retried webhook or job cannot pay twice.

### Background jobs (`app/workers`)

Each file exports `JOBS = [(seconds, fn)]`. The runner finds them, runs each one on its interval in its own transaction, and records a heartbeat that the admin Health tab shows. Every job must be safe to run twice.

| Job | Every | Does |
|---|---|---|
| `holds` | 30 s | frees seats from unpaid holds |
| `party_lifecycle` | 60 s | completes ended parties; cancels and refunds parties that were pulled and never re-approved, or whose host is suspended |
| `payouts` | 5 min | releases host payouts after the hold |
| `transfers` | 5 min | sends released payouts to hosts |
| `mailer` | 20 s (3 s in dev) | sends queued email |
| `push` | 5 s | sends queued web push |
| `whatsapp` | 10 s / 5 min | sends queued messages; "starts in 2 hours" alerts |
| `reminders`, `saved_alerts`, `follow_alerts` | 5–15 min | party reminders, "filling up", new parties from hosts you follow |
| `points`, `referrals` | 1 min / 10 min | awards points and referral credit |
| `seasons` | hourly | pays last month's city winners once |
| `superhost` | hourly | gives and takes Superhost status |

### Adapters (`app/adapters`)

| Adapter | Dev / tests | Production |
|---|---|---|
| `payments` | `MockGateway` | Razorpay (`PAYMENT_PROVIDER=razorpay`) |
| `payouts` | mock (refused outside dev) | RazorpayX or Razorpay Route |
| `email` | printed to the API log | SMTP |
| `otp` | printed to the log (`OTP_DEV_CODE`) | an SMS provider still has to be added |
| `push` | off without VAPID keys | Web Push |
| `whatsapp` | `off` / `fake` | Meta WhatsApp Cloud API |
| `face` | `fake` for e2e | OpenCV on the server |
| `storage` | local `uploads/` | local `uploads/` served by nginx |

## Frontend (`web/src`)

```mermaid
flowchart TB
  MAIN["main.tsx<br/>QueryClient, AuthProvider, theme, i18n"]
  ROUTER["app/router.tsx<br/>collects features/*/routes.tsx"]
  LAYOUT["app/Layout.tsx<br/>collects features/*/nav.ts"]
  F["features/ (20)<br/>pages + components per area"]
  UI["components/ui<br/>Button, Card, Sheet, badges…"]
  LIB["lib/<br/>api.ts, auth.ts, money, datetime"]
  TYPES["types/api.ts<br/>generated from the API's OpenAPI"]
  MAIN --> ROUTER --> F
  MAIN --> LAYOUT
  F --> UI & LIB
  LIB --> TYPES
```

- **Features plug themselves in.** Each `features/<area>/` can ship a `routes.tsx` and a `nav.ts`, and the app collects them with `import.meta.glob`, so a new screen needs no edit to shared files. The areas are about, admin, auth, booking, consent, feed, home, host, legal, messages, notifications, offers, party, points, profile, reviews, saved, support, tickets and trust.
- **Server state goes through TanStack Query.** `lib/api.ts` adds the token, refreshes it once on a 401 and turns errors into `ApiError`. Tokens live in `localStorage` so the same code works in the browser and in Capacitor.
- **Types are generated, never hand-written.** Run `python -m app.scripts.openapi > ../web/openapi.json && npx openapi-typescript openapi.json -o src/types/api.ts`, then re-export the names you use from `lib/types.ts`. If the API changes shape, `tsc` fails.
- **Forms use react-hook-form + zod.** Styling is Tailwind 4 tokens, with light and dark themes.
- **Languages:** English and Hindi in `i18n/en.ts` / `hi.ts`. A test fails if a key is missing from either.
- **PWA:** `vite-plugin-pwa` (Workbox) caches the app shell; `public/push-sw.js` shows push alerts. QR tickets are drawn with `qrcode`; hosts scan them with `html5-qrcode`.

## Tests and checks

| Layer | Tool | Where |
|---|---|---|
| API | pytest (SQLite by default, Postgres with `TEST_DATABASE_URL`) | `api/tests`, factories in `api/tests/factories` |
| API static | ruff, mypy | `api/pyproject.toml` |
| Migrations | upgrade → `alembic check` → downgrade → upgrade on SQLite and Postgres | `api/tests/test_migrations.py` + by hand |
| Web | tsc, eslint, vitest | `web/` |
| End to end | real Chrome, fresh seeded DB | `e2e/*.mjs` |

## Where to put new code

1. **Table:** add a model in `models/`, autogenerate a migration on a scratch database, then hand-fix it (`DateTime(timezone=True)`, boolean `server_default`, enum CHECK swaps).
2. **Rule:** add a function in a `services/` module that flushes but never commits.
3. **Endpoint:** add it in a new or existing `routers/` file, with schemas in `schemas/`.
4. **Something that runs on a timer:** add a `workers/<name>.py` with `JOBS`.
5. **Outside service:** add an adapter with a fake, and choose it from settings.
6. **Screen:** add it to `features/<area>/pages`, register it in that feature's `routes.tsx`, and add texts to both language files.
7. **Tests:** add a pytest file per feature. If it changes a journey, update or add an `e2e/*.mjs` check.
