#!/usr/bin/env bash
# Update the server to the latest main: code, dependencies, face models, web build, database
# migrations, restart, and a check that it is healthy. Run it as the app user:
#   cd /srv/project-party && deploy/deploy.sh
# If the new version does not become healthy, it says so and tells you how to go back.
set -euo pipefail
ROOT="${ROOT:-/srv/project-party}"
cd "$ROOT"
previous="$(git rev-parse HEAD)"

echo "==> fetching main"
git fetch origin main
git merge --ff-only origin/main            # never a surprise merge on the server
echo "==> api dependencies"
( cd api && .venv/bin/pip install --quiet -r requirements.lock && .venv/bin/pip install --quiet --no-deps -e . )
echo "==> face models"
( cd api && .venv/bin/python -m app.scripts.get_face_models )
echo "==> web build"
( cd web && npm ci --silent && npm run build )
echo "==> database migrations"
( cd api && set -a && . /etc/project-party/api.env && set +a && .venv/bin/alembic upgrade head )
echo "==> restarting"
sudo systemctl restart project-party-api project-party-worker

echo "==> waiting for the API to be ready"
for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/ready >/dev/null 2>&1; then
    echo "OK: $(git rev-parse --short HEAD) is live. Check the admin Health tab for the jobs."
    exit 0
  fi
  sleep 2
done
echo "FAILED: the API did not become ready within a minute."
echo "Read the log:   journalctl -u project-party-api -n 80"
echo "Go back:        git checkout $previous && deploy/deploy.sh"
echo "(If the new version changed the database in a way the old code cannot read, restore last night's backup instead: see docs/OPERATIONS.md.)"
exit 1
