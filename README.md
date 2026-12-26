# Sudoku4Two

[![CI](https://github.com/YazeedSal/Sudoku4Two/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/YazeedSal/Sudoku4Two/actions/workflows/ci.yml)

Sudoku alone, racing a friend on the same grid, or solving one grid together.

## Layout

| Folder | Contents |
|---|---|
| `web/` | React + TypeScript website (Vite) |
| `api/app/` | FastAPI server |
| `api/engine/` | Puzzle solver, generator and grader. Pure Python, no web or database imports |
| `api/app/game/board.py` | The rules of a move, shared by all game modes. No web or database imports |
| `contract/` | The API and live message contract shared by web and server |
| `scripts/` | Development scripts |

## Run it

Needs Node 24+, [uv](https://docs.astral.sh/uv/) and PostgreSQL 16+ installed (it does not need to be running).

```sh
make setup   # install dependencies
make dev     # database, API on :8000, website on http://localhost:5173
make fill    # the full puzzle bank; `make dev` only makes a small one
make test
make lint
make db-stop # stop the project's database
```

The puzzle bank has numbered solo levels and separate puzzles for rooms. To choose the sizes:
`uv run python -m app.puzzles.fill --levels 100 --rooms easy=20 expert=5` in `api/`. It only adds
what is missing, and level numbers never change. A production server needs this once after
`alembic upgrade head`.

`make dev` writes password reset links to the server log: there is no email provider yet.
Open the website as `http://localhost:5173`; other origins are refused. Settings are listed in
`.env.example`, the identity endpoints in `contract/README.md`.

Before going live: serve over HTTPS, set `PUBLIC_URL`, add an email provider in
`api/app/identity/mail.py`, run `alembic upgrade head`, and if the proxy is on another machine
give uvicorn its address in `--forwarded-allow-ips`.

On a database with games finished before XP existed, run `uv run python -m app.xp.backfill` in
`api/` once after upgrading. It only adds missing awards, so it is safe to repeat.

The development database lives in `.pgdata/` on port 5433, separate from any system PostgreSQL.

## Rules

- The server decides what is correct. The solution never goes to the browser, and times or XP sent by it are never trusted.
- Every puzzle has exactly one solution.
