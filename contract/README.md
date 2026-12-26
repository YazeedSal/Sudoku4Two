# The contract

What the website and the server say to each other. Both are built from it, so change it first.

| File | What it is |
|---|---|
| `api/app/contract/` | **The source of truth** (Pydantic models) |
| `contract/openapi.json` | REST schema, generated |
| `contract/live.schema.json` | WebSocket message schema, generated |
| `web/src/contract/rest.ts`, `live.ts` | TypeScript types, generated |

## Changing it

1. Edit the models in `api/app/contract/`. REST endpoints are declared in `routes.py`.
2. Run `make contract`.
3. Add examples to `api/tests/contract/`, then run `make test lint contract-check`.
4. Commit the models and the generated files together.

Never edit generated files. `routes.py` exists only to build `openapi.json`: it is never mounted
in `app.main`. The server writes its own routes with the same paths, models and status codes.

## Conventions

- **Grid:** 81 characters, row by row, `0` for empty. Cell index 0-80 = `row * 9 + column`.
- **Notes:** 81 numbers, one per cell. Digit `d` is bit `d - 1`: notes 1 and 3 are `0b101` = 5.
- **Times** are UTC (`2026-12-24T12:00:00Z`). **Durations** are whole milliseconds.
- Every field is always present; "no value" is `null`. Unknown fields are rejected.
- A browser never says who it is, how long it took, or what it scored. The server knows who
  from the session cookie (see Identity).
- The solution is in no message. The server only says which entered cells are `wrong`, and not
  even that in a solo game that hides mistakes.

## REST

| Call | Body | Returns |
|---|---|---|
| `GET /api/levels?difficulty=&page=&page_size=` | | `LevelPage` |
| `POST /api/games` | `{level_id, show_mistakes}` | 201 `SoloGame` |
| `GET /api/games/{game_id}` | | `SoloGame` |
| `POST /api/games/{game_id}/moves` | `{move_id, action}` | `SoloMoveResponse` |
| `POST /api/games/{game_id}/pause` | | `SoloGame` |
| `POST /api/games/{game_id}/resume` | | `SoloGame` |
| `GET /api/me/stats` | | `PlayerStats` |
| `GET /api/me/games?page=&page_size=` | | `GameHistoryPage` |
| `POST /api/rooms` | `{mode, difficulty}` | 201 `Room` |
| `GET /api/rooms/{join_code}` | | `Room` |

An action is `{"kind": "set", "cell", "digit"}`, `{"kind": "clear", "cell"}` or
`{"kind": "toggle_note", "cell", "digit"}`.

Every error is `{"error": {"code", "message", "fields"}}`.

| Status | Codes |
|---|---|
| 400 | `invalid_token` |
| 401 | `unauthorized`, `invalid_credentials` (sign-in) |
| 403 | `forbidden`, `invalid_credentials` (wrong current password) |
| 404 | `not_found` |
| 405 | `method_not_allowed` |
| 409 | `game_not_active`, `game_paused`, `given_cell`, `cell_filled`, `move_id_reused`, `username_taken`, `email_taken`, `already_signed_in` |
| 422 | `validation_error` |
| 429 | `rate_limited` |
| 500 | `internal_error` |
| 503 | `service_unavailable` |

`fields` names the invalid fields. Errors never repeat what was sent.

## Identity

| Call | Body | Returns |
|---|---|---|
| `POST /api/auth/guest` | | 201 `Me`, or 200 if already signed in |
| `GET /api/auth/me` | | `Me` |
| `PATCH /api/auth/me` | `{new_display_name}` | `Me` |
| `POST /api/auth/sign-up` | `{username, email, password}` | 201 `Me` |
| `POST /api/auth/sign-in` | `{identifier, password}` | `Me` |
| `POST /api/auth/sign-out` | | `Done` |
| `POST /api/auth/sign-out-all` | | `Done` |
| `POST /api/auth/password` | `{current_password, new_password}` | `Me` |
| `POST /api/auth/password-reset` | `{email}` | 202 `Done` |
| `POST /api/auth/password-reset/confirm` | `{token, new_password}` | `Done` |
| `POST /api/auth/delete` | `{password}` | `Done` |

- The session is an HttpOnly cookie that the browser handles. The website never sees it.
- Every request that changes something, and the WebSocket handshake, needs an `Origin` header
  from an allowed origin. Browsers send it by themselves; other clients must add it.
- A visitor starts with `GET /api/auth/me`; on 401, `POST /api/auth/guest`.
- Signing up as a guest keeps the same `user_id` and display name. Signing in to another account
  from a guest session leaves the guest's progress with the guest; nothing is merged.
- `identifier` is an email or a username, without surrounding spaces.
- Changing the password ends all other sessions. Resetting it ends all sessions.
- The reset link is `PUBLIC_URL/reset-password#token=...`. The website reads the token after `#`
  and sends it to `password-reset/confirm`.
- `password-reset` answers the same whether or not the email has an account. `sign-up` does say
  `email_taken`: without email confirmation it could not hide that anyway.
- A 429 has a `Retry-After` header in seconds.

| Limited | Attempts |
|---|---|
| New guests, per address | 20 an hour |
| Sign-up, per address | 10 an hour |
| Sign-in: per address / per address and name / per name | 30 / 10 / 50 in 15 minutes |
| Reset request: per address / per email | 10 / 3 an hour |
| Reset confirm, per address | 20 an hour |
| Current password (change, delete), per user | 10 in 15 minutes |

The limits are kept in the server process (see `api/app/identity/ratelimit.py`, also for which
client address is used behind a proxy).

## Live connection

`/api/live/{game_id}`, one JSON message per frame, told apart by `type`.

| Client sends | Server sends |
|---|---|
| `join`, `ready`, `move`, `cursor`, `give_up`, `ping` | `joined`, `state`, `player_joined`, `player_left`, `player_reconnected`, `player_ready`, `countdown`, `move_accepted`, `move_rejected`, `opponent_progress`, `partner_cursor`, `finished`, `error`, `pong` |

A refused connection gets `error`: `room_full` (a third player), `not_found`, or `not_joined`
(something sent before `join`).

`ping` carries a `ping_id`, which the `pong` repeats. Race and co-op only; solo uses REST.

### Rules for moves

- `move_id` is new for every move. Sending the same move again is safe: the server does not apply
  it twice, and answers with the original `move_accepted` (same `seq`). The same id with a
  different action is rejected with `move_id_reused`.
- `seq` counts the accepted moves on the board **you** see: your own in a race, the shared one in
  co-op. It starts at 0 and goes up by 1 for every accepted move, also one that changes nothing.
  Rejected moves and resends do not count.
- A client applies `move_accepted` only if its `seq` is the last one plus 1. A lower or equal
  `seq` is old: ignore its changes. A higher one means something was missed: reconnect.
- `changes` lists every cell the move touched, as it is now.
- `set` replaces whatever digit the player entered before; it does not need a `clear` first. It also
  removes the cell's own notes, and that digit's note from every cell in the same row, column or box.
- `cell_filled` is only for `toggle_note` on a cell that holds a digit. Changing a given is `given_cell`.
- A move that changes nothing (the digit already there, clearing an empty cell without notes) is
  accepted with empty `changes`, and never counts as another mistake.
- Every `set` of a wrong digit counts as one mistake. Removing the digit does not take it back.

## Flows

### Solo game

1. `GET /api/levels?difficulty=easy`, pick a level, `POST /api/games`. Each level says whether you
   have `completed` it, your `best_time_ms`, and your `active_game_id`: continue that with
   `GET /api/games/{game_id}`. Starting the level again instead abandons it.
2. Each move: `POST .../moves`. Apply `changes`, show `mistakes`.
3. `pause` and `resume` as needed; `elapsed_ms` does not count pauses. Repeating either is harmless.
4. To continue later: `GET /api/games/{game_id}`.
5. When `status` is `finished`, `result` and `xp` are filled.

- A game is its player's alone: for anyone else it is `not_found`. There is at most one active
  game per player and level.
- While paused, moves are refused with `game_paused`. After the end, moves, `pause` and `resume`
  are refused with `game_not_active`.
- A resent move is answered even when the game is paused or over by then. `seq` and `changes` are
  the original ones; the counters, `status` and `result` are those of now. The server remembers the
  last 256 moves of a game, and none of an abandoned one.
- `result.player_id` is `p1`, the only seat. `duration_ms` is null unless the game was finished.

**Time.** The server measures it, from the start to the end of the game, without pauses. A closed
tab cannot report itself, so time is counted from one request on the game (accepted move, `GET`,
`pause`, `resume`) to the next, **at most 5 minutes for each such gap**. Leaving costs at most that,
and thinking for less between two moves counts in full. A page may `GET` the game now and then while
the grid is visible, so that longer thinking counts too.

**Limits, per player:** 600 moves a minute, 60 game starts in 10 minutes.

`show_mistakes` is the player's setting, chosen at the start and fixed for that game:

- **Shown:** wrong digits are marked at once. The third mistake (`mistake_limit`) ends the game with
  `status: "failed"`. To restart, call `POST /api/games` again with the same level.
- **Hidden:** `mistakes` is `null` (also in `result`), `wrong` is always false, and there is no limit. If the grid is
  full but the game is still `active`, tell the player that something is wrong, not where.

### XP, levels and streaks

The server awards XP once, together with the end of a solved game; failed and abandoned games earn
nothing. `xp` holds the `amount`, its `parts` (`solved`, `no_mistakes`, `speed`, or only `repeat`
for a level solved before) and the player level before and after. A resend and a later `GET` give
the same. It is `null` for every other game. The numbers are in `api/app/xp/rules.py`.

- `speed` is only for the first attempt at a level: starting it again, or any earlier game, loses it.
- `no_mistakes` also applies when mistakes are hidden. After such a game is solved, its presence
  says whether there was any mistake, never how many or where.
- A streak counts consecutive **UTC** days with a solved game. It stands until a whole day is missed.
- `GET /api/me/...` is about the caller only, guest or account. A guest who signs up keeps everything.
- `GET /api/me/games` lists ended games, newest first. It never has mistake counts.

### Race

1. A player calls `POST /api/rooms` with `mode: "race"` and shares the `join_code`.
2. The friend looks it up with `GET /api/rooms/{join_code}`.
3. Both connect and send `join`. Each gets `joined`, then `state` (no board yet).
   The first player also gets `player_joined`.
4. Both send `ready`; the other sees `player_ready`.
5. Both get `countdown` with `starts_at`. Use `server_time` to correct the local clock.
6. At the start, both get `state` with `status: "active"` and the puzzle.
7. A mover gets `move_accepted` or `move_rejected`. The other gets only `opponent_progress`:
   two counts, never digits or cells.
8. First to complete the grid wins. Both get `finished`. `give_up` makes the other the winner.

In a race the server never sends `partner_cursor`, or a `move_accepted` for the other's move.
The message shapes cannot enforce who receives what: the server must, and test it.

### Co-op

Steps 1-6 as above with `mode: "coop"`; there is one shared board.

7. `move_accepted` goes to **both** players; `player_id` says who moved. `move_rejected` goes only
   to the mover. Moves are applied in the order the server receives them.
8. `cursor` from one player arrives at the other as `partner_cursor`.
9. When the grid is complete, both get `finished` with outcome `solved`.

### Reconnecting

1. Connect again and send `join` with `last_seq` (the last `seq` applied).
2. You get `joined`, then a full `state`. Replace everything with it. The others get
   `player_reconnected` (they got `player_left` when you dropped).
3. Resend any move that was never answered, with the same `move_id`.

The server may later use `last_seq` to send only what was missed; for now it always sends `state`.
The partner's cursor is not in `state`: it returns when they next move it.
