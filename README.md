# Project Party

A self-serve marketplace where anyone in India can list a small party and sell seats to verified strangers.

## Structure

| Folder | What it is |
| --- | --- |
| `web/` | React + TypeScript + Vite PWA |
| `api/` | FastAPI backend (all business logic: money, seats, permissions) |
| `supabase/` | SQL migrations, RLS policies, seed data |
| `.github/workflows/` | CI and deploy |

## Rules

- Anything involving money, seats or permissions goes through FastAPI.
- Secrets (Supabase service key, Razorpay keys) live only in the API's environment, never in `web/`.
- `main` is always deployable. Changes go through a pull request reviewed by the other dev.
- Branch names: `feat/...`, `fix/...`, `chore/...`.

## Getting started
Everything runs locally with no paid service and no Docker. Needs Python 3.12 and Node 20+.

```bash
# API (SQLite file dev.db is created on first run)
cd api && python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"
cp .env.example .env            # then edit if you want

# Web
cd ../web && npm install && cp .env.example .env

# Run both (API on :8000, web on :5173)
cd .. && scripts/dev.sh
```

Checks before every PR: `cd api && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app tests && .venv/bin/pytest -q`,
and `cd web && npm run lint && npm run typecheck && npm test && npm run build`.
After changing an endpoint, regenerate the web types in the same PR: `cd web && npm run gen:api`.

Fill the feed with 30 sample parties (hosts `host1@seed.example` to `host8@seed.example`, password `password123`; safe to run twice): `cd api && .venv/bin/python -m app.scripts.seed`.

Create an admin (the account must exist first): `cd api && .venv/bin/python -m app.scripts.make_admin you@example.com`.

## Conventions
- Endpoints take the database as `session: DbSession` (from `app.core.db`). It commits before the response is sent
  and rolls back on any error, so services only `flush()` and never commit. Return schemas built inside the endpoint.
- To save something and still return an error (e.g. revoke tokens on reuse), **return** `error_response(...)` instead of raising: raising rolls the transaction back.
- Tables are created from the models at dev startup (no migrations yet). It never alters a table, so after changing a model delete `api/dev.db` and restart.
- Time comes from `clock.utcnow()` (import `from app.core import clock`), never `datetime.now()`, so tests can freeze it.
- Background jobs: export `JOBS = [(seconds, async_fn)]` from `app/workers/<name>.py`; use `core.db.transaction()`; keep them idempotent.
- New model: add `app/models/<name>.py` (use `Entity`, `str_enum`); no other file needs editing.
- Who builds what from S4 on: `docs/PLAN-SPLIT.md` (read it first), then your own plan: `DEV-A-PLATFORM-PLAN.md`, `DEV-B-GUEST-PLAN.md` or `DEV-C-HOST-PLAN.md`.
- Contracts between areas: `docs/SEAMS.md`.
