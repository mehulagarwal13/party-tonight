# Going live: what is free today and what each paid piece replaces

Everything runs locally for free. Each paid service plugs in behind one small interface, so adding it means writing
one file, not changing callers. Nothing below is built yet unless it says so.

| Today (free stand-in) | File | Real service later | What to write |
|---|---|---|---|
| `MockGateway` (payments, refunds, signed webhook) | `adapters/payments.py` | A payment provider with marketplace payouts | A class with the same four methods; point `get_gateway()` at it; keep the webhook route and the signature check |
| Console OTP sender (prints the code in the log) | `adapters/otp.py` | An SMS provider (India needs DLT registration, so start early) | A class with `send(phone, code)`; production refuses to start without one |
| Manual identity approval by an admin | `services/verification.py` | A KYC provider | Replace the admin approval with the provider's result; keep `require_verified` |
| In-app notifications only (email/SMS are log-only) | `services/notifications.py` | Email and SMS/WhatsApp providers | A worker that reads new rows and sends them |
| Files on local disk | `adapters/storage.py` | Object storage | A class with `save/read/delete/public_url` |
| SQLite file | `core/db.py` | Postgres | Change `DATABASE_URL`; the code already avoids SQLite-only features |
| In-process jobs | `workers/` | A job runner if you run several servers | The jobs are idempotent, so extra workers are safe; a shared queue is optional |

## Before real users
- **Secrets:** the app refuses to start outside dev with the default `JWT_SECRET`, `PAYMENT_WEBHOOK_SECRET` or `ID_HASH_SECRET`. Set all three, 32+ random characters (never change `ID_HASH_SECRET` later: it keys the ID-number fingerprints).
- **Trust gates:** keep `ENFORCE_TRUST_GATES=true` (the default). Only the test suite turns it off.
- **Migrations: not done.** Tables are created from the models at dev startup and never altered. Before the first real deployment add Alembic with a baseline migration (the models are already auto-imported, so `Base.metadata` is complete), and never use dev-style table creation on production data.
- **Backups: not done.** SQLite needs the database file copied regularly; Postgres needs automated backups with point-in-time recovery.
- **Rate limits** are in memory and per process. With more than one server, move them to a shared store.
- **Legal:** terms, privacy, refund policy and the host agreement are templates, not legal advice. Alcohol rules differ by state; "served alcohol" is switched off.
- **Accounts for people we ban** are blocked by profile status; fingerprinting repeat offenders is not built.
- **CI** (`.github/workflows`) has not run on GitHub yet; confirm it is green on the first pull request.

## Already in place
Security headers on every response, CORS limited to known origins, uploads checked by content and stripped of metadata,
refresh-token reuse detection, per-person and per-address rate limits on sign-in, codes and reports, an audit log of every
admin action, one-switch suspension that also ends sessions, idempotent webhooks and refunds, and database constraints
that make overselling and double refunds impossible.
