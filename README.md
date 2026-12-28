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
what is missing, and level numbers never change. On a server, `scripts/release.sh` runs it at
every deploy.

`make dev` writes password reset links to the server log: there is no email provider yet.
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

On a database with games finished before XP existed, run `uv run python -m app.xp.backfill` in
`api/` once after upgrading. It only adds missing awards, so it is safe to repeat.

The development database lives in `.pgdata/` on port 5433, separate from any system PostgreSQL.

## Live games

Race and co-op live in PostgreSQL (`api/app/live/`); delivery between the two connections, and
the list of players waiting for a quick match, are in the memory of the server process, so
**run one process**. With several, `app/live/hub.py` needs a
shared channel and presence store (such as Redis pub/sub), as do the rate limits. Protocol-level
heartbeat is uvicorn's (`--ws-ping-interval`, 20 s by default). The server refuses messages over
1024 characters, but only after receiving them, so `scripts/start.sh` also passes
`--ws-max-size 4096`.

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

## Publish

One service (the `Dockerfile`) serves the website and the API. `render.yaml` describes it and its
database on [Render](https://render.com). It costs about 14 US dollars a month (service 7,
database 6, disk and storage under 1); check their pricing page. The free plans do not work here:
no step before a deploy, no backups, and the server sleeps.

### The first time

1. Get the code to GitHub on `main`, and wait until every CI check is green.
2. Sign up at [dashboard.render.com](https://dashboard.render.com) and add a payment method.
3. Change `region` in `render.yaml` now if you want another than `frankfurt` (both places). It
   cannot be changed later.
4. For notifications, make a key: `cd api && uv run python -m app.push.keys`.
5. **New > Blueprint**, connect this repository, branch `main`. Fill in what it asks for:
   - `VAPID_PRIVATE_KEY`: the key from step 4 (only the part after `=`). Keep a copy.
   - `VAPID_SUBJECT`: `mailto:` and an address where a push service can reach you.

   Both may stay empty: notifications are then off.
6. **Deploy Blueprint**. The first deploy also makes the puzzles, which takes 10 to 30 minutes (see the
   service's **Logs**). If it stops after 30 minutes, choose **Manual Deploy > Deploy latest
   commit**: it goes on where it was.
7. Open the `https://….onrender.com` address shown on the service's page.

Until an email provider is set up, password reset emails are not sent.

From then on every push to `main` whose checks pass is deployed. The site is unreachable for some
seconds each time: the old server stops before the new one starts, because live games allow only
one. Never add a second instance.

### Your own domain

1. Service > **Settings > Custom Domains > Add Custom Domain**.
2. At your domain's DNS provider add the records Render shows, and remove any `AAAA` records.
   Back in Render click **Verify**. The certificate comes by itself.
3. Service > **Environment**: add `PUBLIC_URL` = `https://your.domain` (exactly the address
   people will use, without a slash at the end) and save and deploy. Without this, nobody can
   play or sign in there.
4. In **Custom Domains** set **Render Subdomain** to **Disabled**, so there is one address.

### Backups

Render keeps the database recoverable for the last 3 days (7 on a Pro workspace). For older
copies use database > **Recovery > Create export** and download the file; Render keeps exports
for 7 days.

To go back to an earlier moment:

1. Service > **Settings > Suspend**, so nothing new is written.
2. Database > **Recovery > Point-in-Time Recovery > Restore database**. Name it
   `sudoku4two-db-2`, pick a time, **Start Recovery**, and wait until it is available.
3. In `render.yaml` change `sudoku4two-db` to `sudoku4two-db-2` (both places), push, and in the
   Blueprint click **Manual Sync**.
4. Resume the service and check the site. Delete the old database only when all is well.

To load an export instead, see Render's page "PostgreSQL recovery and backups" (`pg_restore`).

### Roll back

Service > **Deploys**, **Rollback** next to the last good deploy, confirm. This turns automatic
deploys off: after fixing the problem, turn them on again under **Settings**. The database is not
rolled back. An older version runs on the newer schema, so a migration that removes or renames
something needs a restore instead.

### The settings

Set by `render.yaml`: `DATABASE_URL` (the `postgresql://` form is accepted), `CLIENT_IP_HEADER`
(which header holds the visitor's address; only Render's proxy makes it trustworthy, so change
it on another host). Render itself gives `PORT` and `RENDER_EXTERNAL_URL`, the default for
`PUBLIC_URL`. `APP_ENV` and `COOKIE_SECURE` keep their safe defaults. To look at flagged
tournament results, use the service's **Shell** tab.

## Rules

- The server decides what is correct. The solution never goes to the browser, and times or XP sent by it are never trusted.
- Every puzzle has exactly one solution.
