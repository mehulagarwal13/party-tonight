#!/usr/bin/env bash
# Run the API (auto-reload) and the web dev server together. Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
export ENVIRONMENT="${ENVIRONMENT:-dev}"  # the API refuses to start as "production" with dev secrets
trap 'kill 0' EXIT
(cd api && .venv/bin/uvicorn app.main:app --reload --port 8000) &
(cd web && npm run dev) &
wait
