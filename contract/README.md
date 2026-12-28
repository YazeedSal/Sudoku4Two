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
| `POST /api/games/{game_id}/hint` | | `SoloHint` (see Hints) |
| `POST /api/games/{game_id}/pause` | | `SoloGame` |
| `POST /api/games/{game_id}/resume` | | `SoloGame` |
| `POST /api/offline/levels` | `{difficulty, count, exclude}` | `OfflineLevels` (see Offline play) |
| `POST /api/offline/results` | `{ticket, result_id, grid}` | `OfflineResult` |
| `GET /api/me/stats` | | `PlayerStats` |
| `GET /api/me/games?page=&page_size=` | | `GameHistoryPage` |
| `POST /api/rooms` | `{mode, difficulty}` | 201 `Room` |
| `GET /api/rooms/{join_code}` | | `Room` (open rooms only, no names; never a quick match) |
| `POST /api/match` | `{search_id, mode, difficulty}` | `QuickMatchStatus` (see Quick match) |
| `POST /api/match/cancel` | `{search_id}` | `Done` |
| `GET /api/tournaments` | | `TournamentList` |
| `POST /api/tournaments` | `{name, difficulty, length_minutes, starts_at}` | 201 `Tournament` |
| `GET /api/tournaments/by-code/{join_code}` | | `Tournament` |
| `GET /api/tournaments/{id}` | | `Tournament` |
| `POST /api/tournaments/{id}/join` | `{join_code}` | `Tournament` |
| `POST /api/tournaments/{id}/start` | | `Tournament` |
| `POST /api/tournaments/{id}/cancel` | | `Tournament` |
| `GET /api/tournaments/{id}/play` | | `TournamentPlay` |
| `POST /api/tournaments/{id}/moves` | `{move_id, puzzle_number, action}` | `TournamentMoveResponse` |
| `POST /api/tournaments/{id}/skip` | `{puzzle_number}` | `TournamentPlay` |
| `GET /api/tournaments/{id}/standings` | | `Standings` |
| `GET /api/social` | | `SocialOverview`: friends with status, requests, invites |
| `GET /api/social/blocks` | | `BlockList` |
| `GET /api/social/settings` | | `SocialSettings` |
| `PATCH /api/social/settings` | `{status_hidden}` | `SocialSettings` |
| `POST /api/social/invite-code` | | `SocialSettings` with a new code |
| `POST /api/social/requests` | `{username}` | `FriendRequestResult` |
| `POST /api/social/requests/by-code` | `{invite_code}` | `FriendRequestResult` |
| `POST /api/social/requests/{public_id}/accept` | | `FriendRequestResult` |
| `POST /api/social/requests/{public_id}/decline` | | `Done` |
| `POST /api/social/requests/{public_id}/cancel` | | `Done` |
| `POST /api/social/friends/{public_id}/remove` | | `Done` |
| `POST /api/social/blocks/{public_id}` | | `Done` |
| `POST /api/social/blocks/{public_id}/unblock` | | `Done` |
| `POST /api/social/invites` | `{public_id, game_id}` | `Done` |
| `POST /api/social/invites/{invite_id}/accept` | | `RoomInviteTarget` |
| `POST /api/social/invites/{invite_id}/dismiss` | | `Done` |
| `GET /api/leaderboard?period=&scope=&limit=` | | `Leaderboard` |
| `GET /api/notifications/settings` | | `NotificationSettings` (see Notifications) |
| `PATCH /api/notifications/settings` | `NotificationSettings` | `NotificationSettings` |
| `GET /api/push` | | `PushState` |
| `POST /api/push/subscriptions` | `{endpoint, keys, replaces}` | `PushSubscriptionInfo` |
| `POST /api/push/subscriptions/remove` | `{endpoint}` | `Done` |

The room endpoints need a player. `POST` answers 503 `service_unavailable` when the bank has no room puzzle of
that difficulty. A player may create 30 rooms and look up 30 codes in 10 minutes (60 lookups per
address).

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
| 409 | `game_not_active`, `game_paused`, `given_cell`, `cell_filled`, `move_id_reused`, `username_taken`, `email_taken`, `already_signed_in`, `penalty`, `tournament_not_running`, `tournament_started`, `join_closed`, `limit_reached`, `wrong_puzzle`, `skip_not_ready`, `own_account`, `blocked_by_you`, `room_full` (invite), `hints_off`, `wrong_player`, `wrong_grid` |
| 422 | `validation_error`, `push_endpoint_refused` |
| 429 | `rate_limited` |
| 500 | `internal_error` |
| 503 | `service_unavailable`, `push_unavailable`, `email_unavailable` |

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
- Signing up as a guest keeps the same `user_id`, and the display name if the guest had chosen
  one; a random guest name becomes the username. Signing in to another account
  from a guest session leaves the guest's progress with the guest; nothing is merged.
- `identifier` is an email or a username, without surrounding spaces.
- Changing the password ends all other sessions. Resetting it ends all sessions.
- The reset link is `PUBLIC_URL/reset-password#token=...`. The website reads the token after `#`
  and sends it to `password-reset/confirm`.
- `password-reset` answers the same whether or not the email has an account. `sign-up` does say
  `email_taken`: without email confirmation it could not hide that anyway.
- On a server that cannot send email it answers 503 `email_unavailable`, whatever the address.
- Only the newest reset link works. An account is sent at most 5 in 24 hours, and the server at
  most 90 to everybody; beyond that nothing is sent and the answer is the same.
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

## Tournaments

Who solves the most puzzles before the time is up. All need a player.

**Which.** A public one is made by the server for every day, 60 minutes, mixed difficulty, at
`TOURNAMENT_DAILY_TIME` (UTC, default 18:00), `TOURNAMENT_DAYS_AHEAD` days early (2). A day
whose start passed while the server was down has none. Any account can host private ones:
10 to 120 minutes, `easy` to `expert` or `mix`, starting at `starts_at` (at most 7 days ahead;
null: in 15 minutes). The host is joined automatically, shares `join_code`, may `start` early
(the start is then 10 seconds later) or `cancel` before the start. A host has at most 3 upcoming
or running ones, a private one at most 100 players.

**Joining** is possible until 5 minutes before the end (`join_closes_at`), without extra time.
Public: accounts only, `join_code: null`. Private: the code, guests too. Joining again is
harmless. A private tournament is `not_found` for everyone but its host and players.

**Playing.**

1. `GET .../play`. While `running`, `puzzle` is the one you are at; otherwise null.
2. `POST .../moves` with that `puzzle_number`. The rules for moves below apply: `move_id` and
   resends, with `seq` counting from 0 on each puzzle. The answer holds `play`, which after
   `solved: true` already has the next puzzle: take its board when `play.puzzle.number` changes.
3. Leaving needs no call. Come back with `GET .../play`. The clock never stops.

- Everyone has the same puzzles in the same order. `mix` goes from easy to expert.
- Wrong digits are always marked. Each one freezes your moves and skips for 10 seconds
  (`locked_until`, error `penalty`).
- **Skipping** gives up the current puzzle, once, and then not again for 10 minutes
  (`skip_available_at`). It counts for nothing. A repeated `skip` of the same number is harmless.
- A move or skip counts if it arrives before `ends_at`, by the server clock; at `ends_at` it is
  `tournament_not_running`. A resend of an accepted move is still answered.
- A move for another puzzle than the one you are at is `wrong_puzzle`: `GET .../play`.
- The sequence is made longer than a very fast player can finish. Should somebody, or should the
  puzzle bank be short, `all_solved` is true and they are done; their time still counts.

**Standings.** Most solved first, then the earlier last solve. Equal results share a `place`.
`top` has at most 20 rows and `you` your own. They are kept for 2 seconds, so polling every few
seconds is fine. `final` once stored, a few seconds after the end.

**XP**, once, when the results are stored: for each puzzle solved half the solo base
(`repeat`, a twentieth, for one you solved in a tournament before), and `place` for the top
places if at least 5 accounts solved something. Numbers: `api/app/xp/rules.py`.

**Checks.** In public tournaments, results far faster than people manage, or with digits entered
as evenly as by a timer, are set aside for a person to look at. Until approved they have no
`place`, are not in others' `top` and earn no XP; `review_notice` says so to that player.
Private tournaments are not checked.

## Friends

All `/api/social` endpoints need an account (403 `forbidden` for a guest). Other players are
addressed by `public_id`, never by the internal user id, and seen as a `PlayerCard`: public id,
username, display name, player level. Never an email.

- **Poll `GET /api/social`** (every 15 to 30 seconds is plenty): friends and their status,
  requests in both directions, and room invites in one answer.
- A request goes by the whole username (any case) or by the code of a personal invite link
  (renewable; the website builds the link). If the other had asked already, both become friends.
- **Declining is silent**: the sender goes on seeing the request as waiting. Sending again changes
  nothing; cancelling and sending again shows it to the receiver again.
- **Blocking** ends the friendship and the invites both ways, and drops your own request. The blocked
  player cannot tell: their requests are answered as usual, stay "waiting" and are never shown to
  you. Nothing else treats them differently from a stranger; they can still join a room by a code
  they have. You cannot send a request to somebody you blocked (`blocked_by_you`).
- Unblocking does not bring back requests made meanwhile.

**Status** (friends only): `offline`, `online`, `solo`, `race`, `coop`, or `waiting` (alone in a
room, waiting for a second player), with the difficulty for the last four. Online means a request
in the last 150 seconds or a live connection; solo, an unpaused game with a request in the last 3
minutes; the live states need a connection. With `status_hidden` a player looks offline to
everyone. The leaderboard is not affected.

**Invites.** A player in a waiting room sends `{public_id, game_id}`. The friend finds it in
`invites`; `accept` returns `game_id` and `join_code` (then join as usual), `dismiss` removes it.
An invite ends when the room fills, starts or disappears, or its sender leaves; after that
`accept` answers 404.

**Leaderboard.** `period` is `week` (from Monday 00:00 UTC, the default) or `all`; `scope` is
`everyone` (default) or `friends` (accounts only). `items` is the top `limit` (50, at most 100);
equal XP shares a rank. `you` is the caller's own rank, also outside the list. Guests are never
listed; for them `you.rank` is the place they would have, and `listed` is false.

| Limited | Attempts |
|---|---|
| Friend requests, found or not: per player / per address | 30 / 60 an hour |
| New invite code, per player | 10 an hour |
| Room invites / leaderboard, per player | 30 / 120 in 10 minutes |

At most 100 friends, 100 unanswered requests of your own and 500 blocked players
(`limit_reached`).

## Notifications

For accounts only; a guest gets 403. An invite needs an account, as does the public tournament,
and a guest is one browser cookie that anybody can make as many of as they like.

Who is told what is in `api/app/notifications/`; how it gets there is a channel (`Channel` in
`messages.py`). Web Push (`api/app/push/`) is the only one so far. A phone app adds its own.

| What | When | Not |
|---|---|---|
| A friend's invite | right after it is sent | if the room can no longer be joined, the two are not friends (which blocking ends), the receiver's page is visible (it asked for `/api/social` in the last 35 s), or they switched invites off |
| A tournament you joined | 10 minutes before the start, or as soon as the server is up again after that | if you joined later than that, it was cancelled, it has started, or you switched tournaments off |
| The host starts early | at once, to everybody but the host | to anybody who had the reminder already |

Each player is told once per tournament, also across restarts. Inviting the same friend into the
same room again says nothing; after a dismissal it does, at most 5 times in 10 minutes per pair.
Sending happens after the commit, in the background. What is waiting to be sent is lost in a restart.

**Subscriptions.** `available: false` in `PushState` means that the server has no keys; adding then
answers 503 `push_unavailable`. A subscription belongs to the session that added it and is removed
with it: signing out, signing in as anybody on that device, a password reset, deleting the account.
Changing the password keeps this device only. A session that has run out is not sent to. An address
belongs to one account, the one that added it last, and a session has one address. At most 10 per
account (the oldest go), 20 additions in 10 minutes. `replaces` is for a browser that changed its
address; it must be one of the caller's, else 404.

**Addresses.** Only `https` on port 443 to `fcm.googleapis.com`, `*.push.services.mozilla.com`,
`*.notify.windows.com` and `*.push.apple.com`, else 422 `push_endpoint_refused`. Before each request
the name must resolve to public addresses only. No redirects are followed, a request gets 5 s, and
404 or 410 removes the subscription. No answer, 429 and 5xx are tried twice more; other refusals
are not.

**The message** is encrypted for the browser (RFC 8291, `aes128gcm`) and holds
`{"title", "body", "path"}`: what is shown, and a path inside the site. `TTL` is 10 minutes for an
invite and until just after the start for a tournament. `Topic` lets a later invite from the same
friend, or the same tournament's message, replace one still waiting.

## Live connection

`/api/live/{game_id}`, one JSON message per frame, told apart by `type`.

| Client sends | Server sends |
|---|---|
| `join`, `ready`, `move`, `cursor`, `react`, `give_up`, `leave`, `rematch`, `ping` | `joined`, `state`, `player_joined`, `player_left`, `player_reconnected`, `player_quit`, `player_ready`, `countdown`, `countdown_cancelled`, `move_accepted`, `move_rejected`, `opponent_progress`, `partner_cursor`, `finished`, `rematch_requested`, `rematch_ready`, `reaction`, `reaction_refused`, `match_closed`, `error`, `pong` |

A refused connection gets `error` and is closed: `room_full` (a third player), `not_found`,
`unauthorized` or `rate_limited`. Something sent before `join` gets `not_joined`.

`ping` carries a `ping_id`, which the `pong` repeats. Race and co-op only; solo uses REST.

The handshake needs the session cookie and an allowed `Origin`. When the session ends (sign-out,
password change or reset, deleted account) the connection is closed within 5 seconds, and no
message that changes the game is accepted from it meanwhile.

| Close code | Meaning | Reconnect? |
|---|---|---|
| 1000 | you sent `leave` | no |
| 1008 | origin not allowed (at the handshake) | no |
| 1009 | message too long | yes, but it is a client bug |
| 1011 | server error | yes |
| 1012 | server restarting | yes |
| 4008 | you received too slowly | yes |
| 4400 | too many invalid messages | it is a client bug |
| 4401 | not signed in, or the session ended | after signing in |
| 4403 | room full | no |
| 4404 | no such game | no |
| 4408 | no `join` within 10 seconds | yes |
| 4409 | replaced: the same player connected again | no |
| 4410 | a quick match did not start (`match_closed` came first) | no |
| 4429 | too many messages, connections or failed joins | later |

| Limit | |
|---|---|
| Message length | 1024 characters |
| Messages per connection | 40 at once, then 20 a second; after 100 over that, closed |
| Moves per player | 600 a minute |
| Reactions per player | 5 in 10 seconds (`reaction_refused` with `retry_after_ms`) |
| Invalid messages per connection | 10 |
| Connections per player | 6, and 60 new ones a minute |
| Failed joins | 20 in 10 minutes per player, 40 per address |
| Messages waiting for a slow receiver | 128 |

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

**Limits, per player:** 600 moves a minute, 90 hints a minute, 60 game starts in 10 minutes.

`show_mistakes` is the player's setting, chosen at the start and fixed for that game:

- **Shown:** wrong digits are marked at once. The third mistake (`mistake_limit`) ends the game with
  `status: "failed"`. To restart, call `POST /api/games` again with the same level.
- **Hidden:** `mistakes` is `null` (also in `result`), `wrong` is always false, and there is no limit. If the grid is
  full but the game is still `active`, tell the player that something is wrong, not where.

### Hints

Solo games that show mistakes only. Races, co-op and tournaments have none, and only the numbered
level puzzles can be played solo, so hints cannot be used to solve a room's puzzle.

`POST /api/games/{game_id}/hint` answers from the digits on the board, never from notes. It is the
easiest technique of the engine that helps.

- `kind: "logic"`: `steps` ends with the one digit to `place`. If the easiest technique only rules
  candidates out, the search goes on until a digit can be placed; the steps before are the
  eliminations that digit depends on, and no others.
- `kind: "wrong_digit"`: a digit on the board is wrong, and one step names it. It tells nothing the
  marked board does not, and is not counted.
- `kind: "reveal"`: no technique helps (not on a puzzle of the bank), so one digit is given.

Each step has a `name`, `where` to look (with `area`), `why` (with `cells`) and the `action`. The
website shows `where` first and the rest when asked. The words come from `app/game/hint_text.py`;
rows, columns and boxes are counted from 1.

- Nothing else of the solution is sent.
- `hints_used` counts a hint once for each position: asking again about the same digits, also after
  a lost reply or after notes, gives the same hint and counts nothing. So the call needs no id.
- The answer is about `grid` at `seq`. Send it after the moves before it have been answered, and
  drop it when the digits change.
- Refused: `hints_off` (mistakes are hidden), `game_paused`, `game_not_active`, `not_found`
  (another's game, or not a solo game), `rate_limited` (90 a minute per player).
- A game with a hint earns the base XP without `speed` and `no_mistakes`, and sets no best time:
  the level counts as `completed`, but `best_time_ms` (levels and stats) leaves the game out. So
  does the skill estimate of quick match.

### Offline play

Solo levels downloaded to the device and solved without a connection. Guests too. Races, co-op,
tournaments, hints and everything else need the server.

1. `POST /api/offline/levels` gives the lowest numbered levels of a difficulty that the player has
   not solved and does not name in `exclude` (at most 20 a time): the clues, never the solution,
   and a `ticket` that records that this player was given this level.
2. The device works the solution out from the clues (every puzzle has exactly one) to mark
   mistakes, and runs the game by itself: three shown mistakes end an attempt, as online. Failed
   and unfinished attempts are never sent.
3. A solved grid is kept on the device until `POST /api/offline/results` has taken it, with the
   ticket and a `result_id` the device chose for this solve.

What the server does with a result:

- It takes the grid only. There is no time and no mistake count, since neither could be checked.
  The grid must be the solution (`wrong_grid`), the ticket one it issued (`not_found`) and the
  caller's own (`wrong_player`: a device that changed hands never gives a result to another).
- It is **counted once**: the same `result_id` gets the same answer however often and from however
  many places it is sent (`move_id_reused` if the id comes with another grid or level).
- It becomes a finished solo game, ended when it **arrived**: that day counts for the streak and
  the weekly ranking.
- **XP:** the base only (`solved`), without `no_mistakes` and `speed`; for a level solved before,
  also online in the meantime, what a repeat gives. An online game of the level that is still open
  stays open.
- It sets no best time, and is left out of average times and the skill estimate of quick match.
  In the history it has `offline: true` and `elapsed_ms: 0`; in `SoloGame` mistakes are hidden.
- A level that was downloaded earns **no speed bonus** online afterwards: it could be studied
  before the clock ran.
- **Limit:** 30 results per player and UTC day (`OFFLINE_GAMES_PER_DAY` in `app/xp/rules.py`).
  Further ones are answered 429 `limit_reached` with `Retry-After`; the device keeps them and
  sends them the next day, so nothing is lost. Also 30 downloads and 120 submissions in 10 minutes.

On the device, levels and waiting results are stored per user id. Signing up keeps the user id,
so a guest's waiting results go to the account. Results of a player who is not signed in wait; a
guest who signed in to another account cannot come back, so the site warns before that.

### XP, levels and streaks

The server awards XP once, together with the end of a solved game; failed and abandoned games earn
nothing. `xp` holds the `amount`, its `parts` (solo: `solved`, `no_mistakes`, `speed`, or only `repeat`
for a level solved before) and the player level before and after. A resend and a later `GET` give
the same. It is `null` for every other game. The numbers are in `api/app/xp/rules.py`.

- A game with a hint earns neither `speed` nor `no_mistakes` (see Hints).
- `speed` is only for the first attempt at a level: starting it again, or any earlier game, loses it.
- `no_mistakes` also applies when mistakes are hidden. After such a game is solved, its presence
  says whether there was any mistake, never how many or where.
- A streak counts consecutive **UTC** days with a solved game, or a race or co-op game that earned XP. It stands until a whole day is missed.
- `GET /api/me/...` is about the caller only, guest or account. A guest who signs up keeps everything.
- `GET /api/me/games` lists ended games of all kinds, newest first. It never has mistake counts.
  A race or co-op item has no `level_id` or `number`, and says its `outcome`.
- In `PlayerStats` the games, times and `difficulties` are about solo; races and co-op are in
  `races_won`, `races_lost` (also given up or left) and `coop_solved`.

### XP from races and co-op

`finished` and, after the end, `state` carry `xp`: the receiver's own gain, or null. Never the
other's. Parts: `solved` + `won` (completed the race), `raced` (lost it), `forfeit` (won because the
other gave up, left or stayed away), `coop`, `repeat` (puzzle completed before), `same_partner`
(after 5 finished games with one person on a UTC day, a quarter). Except for completing a race, a
player must have entered the right digit in a quarter of the empty cells. Who gives up or leaves,
and an abandoned game, earn nothing. The numbers are in `api/app/xp/rules.py`.

### Race

1. A player calls `POST /api/rooms` with `mode: "race"` and shares the `join_code`. The creator
   has a seat from then on.
2. The friend looks it up with `GET /api/rooms/{join_code}`.
3. Both connect and send `join`. Each gets `joined`, then `state` (no board yet).
   The other also gets `player_joined`.
4. Both send `ready`; the other sees `player_ready`.
5. Both get `countdown` with `starts_at`, about 4 seconds ahead. Use `server_time` to correct the
   local clock. If one un-readies or disconnects, both get `countdown_cancelled`: the game is
   waiting again.
6. At the start, both get `state` with `status: "active"` and the puzzle.
7. A mover gets `move_accepted` or `move_rejected`. The other gets only `opponent_progress`, and
   only when it changes: two counts, never digits or cells.
8. First to complete the grid wins (`won` and `lost`). Both get `finished`. `give_up` or `leave`
   makes the other the winner (`gave_up`).

A wrong digit is marked, counted and **freezes that player for 10 seconds**: `locked_until` in
their `move_accepted` and `state` says until when, and further moves are rejected with `penalty`.
A resend of an accepted move is still answered. There is no mistake limit.

In a race the server never sends `partner_cursor`, `entered_by`, or a `move_accepted` for the
other's move. The message shapes cannot enforce who receives what: the server does, and tests it.

`duration_ms` is from `starts_at` to the finish, by the server clock; null for whoever did not
complete the grid.

### Co-op

Steps 1-6 as above with `mode: "coop"`; there is one shared board.

7. `move_accepted` goes to **both** players; `player_id` says who moved. `move_rejected` goes only
   to the mover. Moves are applied in the order the server receives them.
8. `cursor` from one player arrives at the other as `partner_cursor`.
9. When the grid is complete, both get `finished` with outcome `solved`.

Mistakes are marked and counted for the team, with no freeze and no limit.

**Who entered what.** `state.entered_by` has, per cell, the `player_id` that entered its digit, or
null. To keep it up to date from `move_accepted`: in every change whose `digit` differs from what
you had, the author is `player_id` (none if the digit is 0). Other changes keep their author.

`leave` (or `give_up`, which is the same in co-op) ends your part: the partner gets `player_quit`
and may finish alone. You may join again until the game ends. If you do not, your outcome is
`gave_up`. When both have left, the game is `abandoned`.

### Leaving before the start

`leave` frees the seat and the other gets `player_quit`; a running countdown is cancelled. A room
that loses both players this way is gone at once.

### Rematch

After `finished`, either player sends `rematch`; the other gets `rematch_requested`. When both
have, both get `rematch_ready` with the `game_id` and `join_code` of a new room with the same
players, mode and difficulty, and a different puzzle if the bank has one. Connect to it and
`join` as usual. It cannot be had once the other player left (`leave`) or deleted their account.

### Reconnecting

1. Connect again and send `join` with `last_seq` (the last `seq` applied).
2. You get `joined`, then a full `state`. Replace everything with it. The others get
   `player_reconnected` (they got `player_left` when you dropped). After the end you also get
   a `rematch_requested` or `rematch_ready` that is still open.
3. Resend any move that was never answered, with the same `move_id`.

Connecting again while still connected (a second tab) takes the seat over; the older connection is
closed with 4409.

The server may later use `last_seq` to send only what was missed; for now it always sends `state`.
The partner's cursor is not in `state`: it returns when they next move it.

### Reactions

`react` sends one of a fixed set to the other player, who gets `reaction`; the sender gets nothing
back. There is no free text. Ids: `well_played`, `good_luck`, `wow`, `oops`, `thanks`, `hurry_up`,
`heart`, `laugh`, and in co-op `look_here` with the `cell` pointed at. `cell` is null with every
other id, so nothing about a grid passes in a race; `look_here` there is `forbidden`. They work
while waiting, during a game and after it, and go nowhere if nobody is there. Muting and switching
reactions off is done by the website: the server is not told.

### Quick match

A game with whoever else is looking for one. Guests too. No WebSocket: the page polls, about
every 2 seconds, `POST /api/match` with a `search_id` it chose for this search. The same call
starts the search and keeps it going; the answer is

- `waiting`, with `elsewhere`: other difficulties of this mode where somebody waits now;
- `matched`, with `game_id`: connect and `join` as usual;
- `stopped`: this search was cancelled, or a later one (another tab) took its place.

A search that is not polled for 8 seconds is gone, so closing the page or losing the connection
ends the wait; `cancel` ends it at once. The list is kept in the server process: after a restart
the next poll simply waits again. 503 `service_unavailable` if there are no room puzzles.

**Pairing.** Same mode and difficulty; never a player with themselves (only the latest tab
searches); never two of whom one blocked the other, and nothing says so to either. Among the
rest the closest skill: see `app/live/skill.py` (finished grids of the difficulty, alone or in a
race; never sent to anybody). The accepted difference grows with the longer of the two waits and
after 30 seconds anybody will do; who waited that long comes first. Two who were just paired
meet again only if nobody else is waiting, and after 15 seconds.

**The room** is an ordinary one with both seated and `quick: true` in `joined`. It has no code to
look up, and no third player. Both still send `ready`: a click is the only proof that a person is
there. Each has 15 seconds from the pairing to connect and 30 to be ready (`ready_by` in
`state`); a stopped countdown gives at least 10 more, up to 60 in all. Whoever does not, or
leaves before the start, ends the match: both get `match_closed` (`you_missing` or
`partner_missing`), the room is gone, and the page of the one who was there searches again.
A rematch of a quick match is a quick room too.

| Limited | Attempts |
|---|---|
| New searches: per player / per address | 20 / 120 in 10 minutes |
| Polls and cancels, per player | 90 a minute |

### Absent players

| Game | When | What happens |
|---|---|---|
| Waiting | nobody connected for 1 hour | the room is removed |
| Waiting, quick match | somebody not there or not ready in time | the room is removed (see Quick match) |
| Race | one player away for 2 minutes, the other connected | the absent one is `abandoned`, the other has `won` |
| Race | one away for 2 minutes, the other away for less | nothing yet: whoever comes back in time has `won` |
| Race | both away for 2 minutes | the race is `abandoned` |
| Co-op | nobody connected for 24 hours | `abandoned` |

A server restart loses no game. Nobody is timed out until 30 seconds after it.

**Deleted accounts.** The other player keeps the game and its result; the deleted player's
`display_name` reads "Deleted player". Before the start the seat is freed (`player_quit`), a race
is won by the other (`abandoned` for the deleted one), and a co-op partner may go on alone.
