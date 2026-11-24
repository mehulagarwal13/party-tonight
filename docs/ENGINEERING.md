# Engineering guide

## When to use each skill
| Skill | Use it when |
|---|---|
| system-architect | designing a feature, new module/dependency, hard-to-reverse choice |
| frontend-engineer | anything in `web/`; screens, forms, mobile/Capacitor |
| backend-engineer | routers, services, schemas, webhooks, jobs |
| database-architect | tables, indexes, RLS, migrations, heavy queries |
| security-engineer | auth, input, uploads, payments, secrets, privacy |
| performance-engineer | slow code, feed endpoints, bundle/images, load tests |
| testing-engineer | deciding/writing tests, launch-gate tests |
| code-reviewer | reviewing a diff or PR before merge |
| devops-engineer | CI/CD, Docker, deploys, env config, releases |
| observability-engineer | logs, request IDs, Sentry, alerts, debugging prod |

## Target architecture
**Backend (`api/app`)**: `routers` (HTTP only) -> `services` (rules, transactions) -> `models`; `schemas` (Pydantic), `core` (config, security, db, errors), `workers` (ARQ). Stateless; scale by adding instances. Add a repository layer only if queries get reused across services.

**Frontend (`web/src`)**: `app/` (routes, providers) · `features/<name>/{components,hooks,api.ts}` · `components/ui` (shadcn) · `lib/` (api client, supabase, `native.ts`) · `types/api.ts` (generated). TanStack Query for server state; Tailwind tokens for colour.

## Example prompts
- "Use system-architect and backend-engineer to plan step 7 (ticket tiers API), then wait for my OK."
- "Use frontend-engineer to build template step 1 as a mobile wizard, Zomato-style, Capacitor-safe."
- "Use database-architect and security-engineer to write the RLS migration for party_private and a test that proves it."
- "Use code-reviewer on my current branch against main."
- "Use performance-engineer to find why the feed query is slow; measure first."

## Production-readiness checklist
- [ ] Lint, types and tests green in CI; launch-gate tests (see testing-engineer) pass
- [ ] RLS on every table; no secrets in repo; `pip-audit` / `npm audit` clean
- [ ] All money/seat/permission logic server-side; webhooks verified and idempotent
- [ ] Indexes match hot queries; feed uses keyset pagination
- [ ] `/health` and `/ready` exist; graceful shutdown; migrations backward compatible
- [ ] Structured logs with request IDs; Sentry on API and web; no PII in logs
- [ ] Backups/PITR enabled; rollback tested on staging
- [ ] Works on 5+ real phones at 360px; Core Web Vitals within targets
- [ ] Legal pages, grievance officer and consent flows live (see plan's compliance list)
