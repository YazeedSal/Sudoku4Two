#!/usr/bin/env bash
# Starts the database, applies migrations, then runs API and web. Ctrl+C stops API and web.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
"$root/scripts/db.sh" start
(cd "$root/api" && uv run alembic upgrade head)
trap 'trap - EXIT INT TERM; kill 0' EXIT INT TERM
(cd "$root/api" && exec uv run uvicorn app.main:app --reload --port 8000) &
(cd "$root/web" && exec npm run dev) &
wait -n
