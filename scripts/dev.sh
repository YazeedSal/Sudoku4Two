#!/usr/bin/env bash
# Starts the database, applies migrations, then runs API and web. Ctrl+C stops API and web.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Local only: reset links go to the server log, and the cookie works over plain HTTP.
export APP_ENV="${APP_ENV:-development}" COOKIE_SECURE="${COOKIE_SECURE:-false}"
"$root/scripts/db.sh" start
(cd "$root/api" && uv run alembic upgrade head)
# A small puzzle bank, so that a first start has levels. Takes no time once it is there.
(cd "$root/api" && uv run python -m app.puzzles.fill --levels 10 --rooms 5)
trap 'trap - EXIT INT TERM; kill 0' EXIT INT TERM
(cd "$root/api" && exec uv run uvicorn app.main:app --reload --port 8000 --ws-max-size 4096) &
(cd "$root/web" && exec npm run dev) &
wait -n
