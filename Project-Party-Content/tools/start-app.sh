#!/usr/bin/env bash
# Starts the real app for screen recordings: API on 8206, web on 5206, a throwaway database in tools/.run/
# (never the repo's dev.db). Re-run to reset to fresh sample data. Stop with: tools/stop-app.sh
set -euo pipefail
TOOLS="$(cd "$(dirname "$0")" && pwd)"
REPO="${PP_REPO:-$(cd "$(dirname "$0")/../.." && pwd)}"  # the repo root (this folder lives inside it)
RUN="$TOOLS/.run"
"$TOOLS/stop-app.sh" >/dev/null 2>&1 || true
rm -rf "$RUN" && mkdir -p "$RUN/uploads"
export DATABASE_URL="sqlite+aiosqlite:///$RUN/content.db" ENVIRONMENT=dev FACE_BACKEND=fake UPLOADS_DIR="$RUN/uploads" CORS_ORIGINS='["http://localhost:5206"]'
cd "$REPO/api"
.venv/bin/python -m app.scripts.seed | tail -1
(nohup .venv/bin/uvicorn app.main:app --port 8206 > "$RUN/api.log" 2>&1 &)
cd "$REPO/web"
(VITE_API_URL=http://localhost:8206 nohup npx vite --port 5206 --strictPort > "$RUN/web.log" 2>&1 &)
for i in $(seq 1 40); do curl -fs localhost:8206/ready >/dev/null && curl -fs -o /dev/null localhost:5206 && break; sleep 1; done
curl -fs localhost:8206/ready >/dev/null || { echo "API did not start, see $RUN/api.log"; exit 1; }
PP_DB="$RUN/content.db" node "$TOOLS/seed-demo.mjs"
python3 "$TOOLS/anonymise-db.py" "$RUN/content.db"
# history for the points screens (real award job, scratch database)
"$REPO/api/.venv/bin/python" "$TOOLS/seed-points.py" || echo "points seed skipped (see above)"
echo "app ready: web http://localhost:5206  api http://localhost:8206"
