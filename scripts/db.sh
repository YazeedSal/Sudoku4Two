#!/usr/bin/env bash
# Project-local PostgreSQL in .pgdata, on port 5433. Never touches a system database.
# Development only: it trusts local connections without a password.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
data="$root/.pgdata"
port=5433

start() {
  # Another checkout (git worktree) may already run it; share that one.
  if ! pg_isready -q -h localhost -p $port; then
    launch
  fi
  for db in sudoku4two sudoku4two_test; do
    psql -h localhost -p $port -U sudoku -d postgres -tAc \
      "SELECT 1 FROM pg_database WHERE datname='$db'" | grep -q 1 ||
      createdb -h localhost -p $port -U sudoku "$db"
  done
  echo "PostgreSQL is running on port $port"
}

launch() {
  if [ ! -f "$data/PG_VERSION" ]; then
    initdb -D "$data" -U sudoku --auth=trust --encoding=UTF8 --locale=C.UTF-8 >/dev/null
  fi
  if ! pg_ctl -D "$data" status >/dev/null 2>&1; then
    # No unix socket: its path could exceed the length limit.
    pg_ctl -D "$data" -l "$data/server.log" -w \
      -o "-p $port -c listen_addresses=localhost -c unix_socket_directories=''" start >/dev/null
  fi
}

case "${1:-}" in
  start) start ;;
  stop) pg_ctl -D "$data" -m fast stop ;;
  *) echo "usage: $0 start|stop" >&2; exit 2 ;;
esac
