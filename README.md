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

Setup instructions will be added as each part is scaffolded.
