# Running Project Party

What to look at, and what to do when something is wrong. Everything here uses free tools.

## Every day (2 minutes)
Open **Admin, Health**. Every line should say OK.
- **Background jobs**: each job shows when it last worked. "stopped" means the worker is down or stuck, "failing" shows its last error, "has not reported" means the worker was never started.
- **Unpaid holds that should have expired**: more than 0 means the hold job is not running.
- **Emails that gave up**: more than 0 means mail is failing (see below).
- **Chargebacks open** and **Support**: answer them; chargebacks have deadlines.

Let a free uptime checker watch the site (for example UptimeRobot, a check every 5 minutes on `https://app.example.com/ready`) and email you when it fails. `/ready` also proves the database answers.

## Deploying
`cd /srv/project-party && deploy/deploy.sh` (see `docs/DEPLOY.md`). Do it when few people are online. It stops with instructions if the new version is not healthy.
**Going back:** `git checkout <previous commit> && deploy/deploy.sh`. Migrations only run forward; if a release changed existing database columns in a way the old code cannot read, restore the last backup instead (below) and lose the hours since.

## When something breaks
| What you see | Likely cause | What to do |
|---|---|---|
| Site shows errors; `/ready` fails | API down or database down | `journalctl -u project-party-api -n 80`. `systemctl restart project-party-api`. Check disk space (`df -h`): a full disk stops Postgres |
| Jobs "stopped" or "has not reported" | Worker not running | `systemctl status project-party-worker`, then `journalctl -u project-party-worker -n 80`; `systemctl restart project-party-worker` |
| A job "failing" | A bug or an outside service is down | The Health tab shows the error. Fix, or wait if it is the outside service: jobs retry every turn |
| Emails not arriving; "emails that gave up" | Gmail refused the login or limit reached | Run `python -m app.scripts.send_test_email you@gmail.com`; it explains why. Gmail allows about 500 a day. Waiting emails send by themselves once fixed |
| Guests paid but have no ticket | Payment webhook not arriving | Razorpay dashboard, Webhooks: check recent deliveries and the secret. The payment event confirms the booking; a late one refunds automatically if the hold had ended |
| People stuck at the face check | Models missing or thresholds too strict | `python -m app.scripts.get_face_models`; with models missing every request waits for an admin. If real users are rejected for head turns, loosen the two constants in `services/face_verify.py` |

## Backups
`deploy/backup.sh` runs nightly from cron (database plus uploads, 14 days kept, copy them off the machine too). **A backup you have never restored is a hope, not a backup:** once a month run `deploy/restore-test.sh`. It restores the newest backup into a scratch database, checks that people, parties and the migration version are there, and cleans up. It prints `OK: the backup restores.` or fails loudly.
**Restoring for real:** stop both services, restore the dump into an empty database (`pg_restore --clean --dbname projectparty db-XXXX.dump`), unpack the uploads, start both services, check the Health tab.

## Updating dependencies
Dependabot opens a pull request each week for Python, web and GitHub Actions updates (security fixes are marked). The Python versions are **locked** in `api/requirements.lock` and `api/requirements-dev.lock` (hash-checked) so the server runs exactly what was tested. After changing `pyproject.toml`, refresh both locks from the environment you tested in:
```bash
cd api
.venv/bin/pip freeze --exclude-editable | grep -vi '^project' > /tmp/constraints.txt
.venv/bin/pip-compile --generate-hashes --strip-extras -c /tmp/constraints.txt --output-file=requirements.lock pyproject.toml
.venv/bin/pip-compile --generate-hashes --strip-extras --extra=dev -c /tmp/constraints.txt --output-file=requirements-dev.lock pyproject.toml
```
CI installs from these files, runs every test on SQLite and Postgres, and drives the real flows in a browser (the **e2e** workflow). The **audit** jobs list known security problems; they never block a merge but are worth reading.

## Error reports (optional)
Set `SENTRY_DSN` (Sentry's free plan, or a self-hosted GlitchTip) and `pip install sentry-sdk` to get crashes by email with the stack trace. No request data, cookies, headers or user details are ever sent (see `app/core/monitoring.py`). Without it, errors are in the logs: `journalctl -u project-party-api | grep -i error`.

## Limits of this setup, honestly
- **One server.** The API runs as one process (async). On Postgres with **20,000 parties and 150,000 bookings** a home feed answers in about 10 ms (95th percentile about 60 ms with 40 people browsing at once) and every filter in 4 to 30 ms; `python -m app.scripts.bulk_seed` and `python -m app.scripts.loadtest` reproduce this. The app's own rate limits are kept in each API process's memory, so run **one** API process; nginx's per-visitor cap (see `docs/DEPLOY.md`) is shared. Going to several API processes needs the app's limits moved to a shared store.
- **Photos live on this server's disk** (nginx serves them straight from it) and are backed up with the database. A cloud image store with a CDN is the next step when traffic grows beyond one machine.
- **The restore test and deploy script were exercised here on SQLite and a local Postgres, not on your real server:** run `restore-test.sh` once on the live box.
