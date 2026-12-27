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

`make dev` writes password reset links to the server log and sends no email.
Open the website as `http://localhost:5173`; other origins are refused. Settings are listed in
`.env.example`, the identity endpoints in `contract/README.md`.

## Installable and offline

The production build is installable and opens without a connection: `web/sw/sw.js` keeps the built
files (never anything under `/api/`), and downloaded solo levels are played from IndexedDB (rules
in `contract/README.md`, Offline play). A new version is offered as "Reload" on pages without a
board; nothing reloads by itself. `npm run dev` has no service worker.

To try it locally, with the database and the API's settings pointing at port 4173:

```sh
cd api && PUBLIC_URL=http://localhost:4173 APP_ENV=development COOKIE_SECURE=false \
  uv run uvicorn app.main:app --port 8000
cd web && npm run build && npm run preview   # http://localhost:4173
```

Stop both to see it offline. Use a port other than the one of `npm run dev`: a service worker
belongs to the whole address and would go on serving the built files there. To remove one, use the
browser's site settings (clear site data).

A server of the built site must answer every unknown path with `index.html`, send `sw.js` with
`Cache-Control: no-cache`, and use HTTPS (service workers need it, except on `localhost`).

Before going live: serve over HTTPS, set `PUBLIC_URL`, set up email (below), run `alembic upgrade head`, and if the proxy is on another machine
give uvicorn its address in `--forwarded-allow-ips`.

On a database with games finished before XP existed, run `uv run python -m app.xp.backfill` in
`api/` once after upgrading. It only adds missing awards, so it is safe to repeat.

The development database lives in `.pgdata/` on port 5433, separate from any system PostgreSQL.

## Email

Only password reset links are sent, through [Brevo](https://developers.brevo.com/reference/sendtransacemail):
`BREVO_API_KEY`, `MAIL_FROM` (a sender verified there) and `MAIL_FROM_NAME`. Without a key the
server runs, and the forgot-password page says that no email can be sent. Brevo's click tracking
rewrites links and cannot be switched off for one message, so the link is sent as a plain address;
ask Brevo to switch tracking off for the account, and look at a real reset email before relying on it.
The limits are in `contract/README.md` (Identity).

## The public website

Read when the website is built (environment variables, or `web/.env.production.local`):

- `VITE_SITE_URL`: the public address, for canonical addresses and the picture of shared links.
  Without it there is no canonical address and link previews may show no picture.
- `VITE_CONTACT_EMAIL`: shown on the Privacy and Terms pages. Without it they name no contact.

## Live games

Race and co-op live in PostgreSQL (`api/app/live/`); delivery between the two connections, and
the list of players waiting for a quick match, are in the memory of the server process, so
**run one process**. With several, `app/live/hub.py` needs a
shared channel and presence store (such as Redis pub/sub), as do the rate limits. Protocol-level
heartbeat is uvicorn's (`--ws-ping-interval`, 20 s by default). In production also pass
`--ws-max-size 4096` to uvicorn: the server refuses messages over 1024 characters, but only after
receiving them.

## Notifications

A player who allows it on the account page hears of invites and of tournaments about to start,
also when the site is closed (Web Push). It is off until the server has a key pair:

```sh
cd api && uv run python -m app.push.keys   # prints VAPID_PRIVATE_KEY=...
```

Put that line in `.env` (never in the repository), and `VAPID_SUBJECT=mailto:you@example.com` so
that a push service can reach you. Keep the key: with a new one every device has to turn
notifications on again. The server needs to reach the push services over HTTPS, and the website
needs HTTPS (or `localhost`) and the service worker of the production build: with `npm run dev`
notifications cannot be turned on. On iPhone and iPad it works only for a site added to the home screen.
The rules are in `contract/README.md`.

## Tournaments

The server makes one public tournament a day and stores results by itself (`api/app/tournaments/`).
It needs a full puzzle bank (`make fill`): with the small one of `make dev`, private tournaments
are refused for lack of puzzles. Results that look impossible wait for you; in `api/`:

```sh
uv run python -m app.tournaments.review list
uv run python -m app.tournaments.review approve ENTRY_ID   # or: reject ENTRY_ID
```

The limits are in `app/tournaments/rules.py`. Approving after the end pays that player's XP;
XP already paid to others stays.

## Friends and leaderboards

The server side is in `api/app/social/`, the pages in `web/src/social/`. The rules
are in `contract/README.md`. Online status depends on the single server process, like the live games.

## Rules

- The server decides what is correct. The solution never goes to the browser, and times or XP sent by it are never trusted.
- Every puzzle has exactly one solution.
