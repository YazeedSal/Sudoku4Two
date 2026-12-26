import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { emptyHistory, record, undo } from '../board/moves'
import { empties, right, set, wrong } from '../test-game'
import {
  accepted,
  BOTH,
  FakeSocket,
  joined,
  player,
  socket,
  state,
  waiting,
} from '../test-live'
import type { RoomMode } from '../contract/rest'
import { createLiveGame, RATE_WAIT_MS, type LiveGame } from './game'
import { DEAD_MS, PING_MS, RETRY_MS } from './link'

const [a, b, c] = empties
let games: LiveGame[] = []
let ids = 0

beforeEach(() => {
  vi.useFakeTimers({ now: new Date('2026-12-26T12:00:00Z') })
  FakeSocket.all = []
  ids = 0
})
afterEach(() => {
  games.forEach((game) => game.dispose())
  games = []
  vi.useRealTimers()
  vi.restoreAllMocks()
})

function create(gameId = 'g1') {
  const game = createLiveGame(gameId, {
    open: () => new FakeSocket(),
    newId: () => `move-000${++ids}`,
  })
  games.push(game)
  game.start()
  return game
}

/** Connected and joined to a running game. */
function playing(mode: RoomMode, extra = {}) {
  const game = create()
  socket().open()
  socket().say(joined(mode), state(mode, extra))
  return game
}

const wait = (ms: number) => vi.advanceTimersByTime(ms)
const moves = () => socket().of('move')
/** The server accepts the move last sent. */
function answer(seq: number, filled: number, extra = {}) {
  const move = moves().at(-1)!
  const action = move.action as { cell: number; digit?: number }
  socket().say(
    accepted(seq, action.cell, action.digit ?? 0, filled, {
      player_id: 'p1',
      move_id: move.move_id,
      ...extra,
    }),
  )
}
const at = (game: LiveGame, cell: number) => Number(game.get().board!.grid[cell])

describe('connecting', () => {
  test('joins, and is open once the state is there', () => {
    const game = create()
    socket().open()
    expect(socket().sent).toEqual([{ type: 'join', last_seq: null }])
    expect(game.get().link).toBe('connecting')
    socket().say(joined('race'), state('race'))
    expect(game.get().link).toBe('open')
    expect(game.get().info).toMatchObject({ mode: 'race', you: 'p1', joinCode: 'ABC234' })
  })

  test('a lost connection is made again, with growing waits, and says how far it got', () => {
    const game = playing('coop')
    socket().say(accepted(1, a, right(a), 1))
    socket().drop()
    expect(game.get().link).toBe('retrying')
    for (const delay of [RETRY_MS[0], RETRY_MS[1], RETRY_MS[2]]) {
      const before = FakeSocket.all.length
      wait(delay - 1)
      expect(FakeSocket.all).toHaveLength(before)
      wait(1)
      expect(FakeSocket.all).toHaveLength(before + 1)
      socket().open()
      expect(socket().sent[0]).toEqual({ type: 'join', last_seq: 1 })
      socket().drop(1012)
    }
    wait(RETRY_MS[3])
    socket().open()
    socket().say(joined('coop'), state('coop'))
    // Success starts the waits over.
    socket().drop()
    wait(RETRY_MS[0])
    expect(FakeSocket.all).toHaveLength(6)
  })

  test.each(['online', 'visibilitychange'])('%s does not wait', (event) => {
    playing('race')
    socket().drop()
    const target = event === 'online' ? window : document
    target.dispatchEvent(new Event(event))
    expect(FakeSocket.all).toHaveLength(2)
  })

  test('going offline drops the connection at once', () => {
    const game = playing('race')
    window.dispatchEvent(new Event('offline'))
    expect(game.get().link).toBe('retrying')
    expect(FakeSocket.all[0].closed).toBe(true)
  })

  test('a ping that gets no answer means the connection is dead', () => {
    const game = playing('race')
    socket().say({ type: 'pong', ping_id: 1, server_time: new Date().toISOString() })
    wait(PING_MS)
    expect(socket().of('ping')).toHaveLength(2)
    wait(DEAD_MS)
    expect(game.get().link).toBe('retrying')
  })

  test('so does a join that is never answered', () => {
    const game = create()
    socket().open()
    wait(DEAD_MS)
    expect(game.get().link).toBe('retrying')
  })

  test.each([1001, 1006, 1009, 1011, 1012, 4008, 4408])('close code %i reconnects', (code) => {
    const game = playing('race')
    socket().drop(code)
    expect(game.get()).toMatchObject({ link: 'retrying', stopped: null })
    wait(RETRY_MS[0])
    expect(FakeSocket.all).toHaveLength(2)
  })

  test.each([
    [1000, 'left'],
    [1008, 'refused'],
    [4400, 'broken'],
    [4401, 'signed-out'],
    [4403, 'full'],
    [4404, 'not-found'],
    [4409, 'replaced'],
    [4429, 'too-many'],
  ])('close code %i stops: %s', (code, stopped) => {
    const game = playing('race')
    socket().drop(code)
    expect(game.get().stopped).toBe(stopped)
    window.dispatchEvent(new Event('online'))
    document.dispatchEvent(new Event('visibilitychange'))
    wait(60_000)
    expect(FakeSocket.all).toHaveLength(1)
    game.restart()
    expect(FakeSocket.all).toHaveLength(2)
    expect(game.get().stopped).toBeNull()
  })

  test('a newer tab of the same browser takes over, also from one that is cut off', async () => {
    vi.useRealTimers()
    const old = create()
    socket().open()
    socket().say(joined('race'), state('race'))
    socket().drop()
    await new Promise((resolve) => setTimeout(resolve, 5))
    const newer = create()
    socket().open()
    socket().say(joined('race'), state('race'))
    await vi.waitFor(() => expect(old.get().stopped).toBe('replaced'))
    expect(newer.get().stopped).toBeNull()
  })

  test('another game is not touched by it', async () => {
    vi.useRealTimers()
    const first = create('g1')
    socket().open()
    socket().say(joined('race'), state('race'))
    await new Promise((resolve) => setTimeout(resolve, 5))
    create('g2')
    socket().open()
    socket().say(joined('race'), state('race'))
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(first.get().stopped).toBeNull()
  })
})

describe('the clock', () => {
  test('is corrected by the pong, and the countdown follows the server', () => {
    const game = create()
    socket().open()
    // The server is 30 seconds ahead of this computer.
    const server = (ms = 0) => new Date(Date.now() + 30_000 + ms).toISOString()
    socket().say(joined('race'), waiting('race', { server_time: server() }))
    const [ping] = socket().of('ping')
    wait(200)
    socket().say({ type: 'pong', ping_id: ping.ping_id, server_time: server(-100) })
    socket().say({ type: 'countdown', server_time: server(), starts_at: server(4_000) })
    expect(game.get().status).toBe('countdown')
    expect(game.get().startsAt! - Date.now()).toBe(4_000)
  })

  test('a countdown can be stopped', () => {
    const game = create()
    socket().open()
    socket().say(joined('race'), waiting('race'))
    game.setReady(true)
    const soon = new Date(Date.now() + 4_000).toISOString()
    socket().say({ type: 'countdown', server_time: new Date().toISOString(), starts_at: soon })
    game.setReady(false)
    expect(socket().of('ready')).toEqual([
      { type: 'ready', ready: true },
      { type: 'ready', ready: false },
    ])
    socket().say({ type: 'countdown_cancelled', ready_by: null })
    expect(game.get()).toMatchObject({ status: 'waiting', startsAt: null })
    expect(game.ready()).toBe(false)
  })
})

describe('moves', () => {
  test('show at once, and go one at a time', () => {
    const game = playing('coop')
    game.move(set(a, right(a)))
    game.move(set(b, right(b)))
    expect([at(game, a), at(game, b)]).toEqual([right(a), right(b)])
    expect(moves()).toHaveLength(1)
    answer(1, 1)
    wait(100)
    expect(moves()).toHaveLength(2)
    answer(2, 2)
    expect(game.get().pending).toBe(0)
  })

  test('an unanswered move is sent again with the same id after a reconnect', () => {
    const game = playing('race')
    game.move(set(a, right(a)))
    const [first] = moves()
    socket().drop()
    expect(at(game, a)).toBe(right(a))
    // Nothing new is taken while cut off.
    expect(game.move(set(b, 1))).toBe(false)
    wait(RETRY_MS[0])
    socket().open()
    socket().say(joined('race'), state('race'))
    wait(100)
    expect(moves()).toEqual([first])
    answer(1, 1)
    expect(game.get().pending).toBe(0)
  })

  test("the partner's moves are applied in order, with who entered what", () => {
    const game = playing('coop')
    socket().say(accepted(1, a, right(a), 1, { move_id: 'theirs-1' }))
    game.move(set(b, right(b)))
    expect(game.get().enteredBy[a]).toBe('partner')
    expect(game.get().enteredBy[b]).toBe('self')
    answer(2, 2)
    expect(game.get().enteredBy[b]).toBe('self')
  })

  test('a gap means something was missed: the state is asked for again', () => {
    const game = playing('coop')
    socket().say(accepted(2, a, right(a), 1))
    expect(FakeSocket.all).toHaveLength(2)
    socket().open()
    expect(socket().sent[0]).toMatchObject({ type: 'join' })
    socket().say(joined('coop'), state('coop'))
    // Again at once would be a loop: this time it waits.
    socket().say(accepted(5, a, right(a), 1))
    expect(FakeSocket.all).toHaveLength(2)
    expect(game.get().link).toBe('retrying')
  })

  test('an old answer changes nothing', () => {
    const game = playing('coop')
    socket().say(accepted(1, a, right(a), 1), accepted(1, a, wrong(a), 1))
    expect(at(game, a)).toBe(right(a))
  })

  test('rate_limited: the same move is tried again later', () => {
    const game = playing('race')
    game.move(set(a, right(a)))
    const [first] = moves()
    socket().say({ type: 'move_rejected', move_id: first.move_id, reason: 'rate_limited' })
    wait(RATE_WAIT_MS - 1)
    expect(moves()).toHaveLength(1)
    wait(1)
    expect(moves()).toEqual([first, first])
    expect(game.get().pending).toBe(1)
  })

  test('cell_filled: the move is dropped, and it is said', () => {
    const game = playing('coop')
    game.move({ kind: 'toggle_note', cell: a, digit: 1 })
    socket().say(accepted(1, a, right(a), 1, { move_id: 'theirs-1' }))
    socket().say({ type: 'move_rejected', move_id: moves()[0].move_id, reason: 'cell_filled' })
    expect(game.get()).toMatchObject({ pending: 0, event: { kind: 'partner-faster' } })
    expect(at(game, a)).toBe(right(a))
    expect(FakeSocket.all).toHaveLength(1)
  })

  test('a wrong digit in a race freezes by the server clock, and later moves are let go', () => {
    const game = create()
    socket().open()
    const server = (ms = 0) => new Date(Date.now() - 60_000 + ms).toISOString()
    socket().say(joined('race'), state('race', { server_time: server() }))
    game.move(set(a, wrong(a)))
    game.move(set(b, right(b)))
    wait(100)
    answer(1, 1, { mistakes: 1, locked_until: server(10_000) })
    expect(game.get()).toMatchObject({ pending: 0, mistakes: 1, event: { kind: 'frozen' } })
    expect(game.get().lockedUntil! - Date.now()).toBe(10_000)
    expect(at(game, b)).toBe(0)
    expect(game.move(set(c, right(c)))).toBe(false)
    wait(10_000)
    expect(game.get()).toMatchObject({ lockedUntil: null, event: { kind: 'unfrozen' } })
    expect(game.move(set(c, right(c)))).toBe(true)
  })

  test('a freeze survives a reconnect', () => {
    const game = playing('race', {
      locked_until: new Date(Date.now() + 5_000).toISOString(),
    })
    expect(game.move(set(a, 1))).toBe(false)
  })
})

describe('co-op undo leaves what the partner did since', () => {
  /** Enters `actions` as this player, remembering them for undo as the page does. */
  function enter(game: LiveGame, ...actions: ReturnType<typeof set>[]) {
    let history = emptyHistory
    actions.forEach((action) => {
      history = record(history, game.get().board!, action, game.stamp())
      game.move(action)
      wait(100)
      const filled = [...game.get().board!.grid].filter(
        (d, cell) => d !== '0' && game.get().board!.puzzle[cell] === '0',
      ).length
      answer(game.stamp() + history.undo.length, filled)
    })
    return history
  }
  const press = (game: LiveGame, history: typeof emptyHistory) => {
    const result = undo(history, game.get().board!, game.isWrong, game)
    if (result.targets) game.restore(result.targets, result.since)
    wait(100)
    return result
  }

  test('a cell the partner changed is skipped, and the step before is undone', () => {
    const game = playing('coop')
    const history = enter(game, set(a, right(a)), set(b, right(b)))
    // The partner erases b and enters the same digit: it is theirs now.
    socket().say(accepted(3, b, 0, 1), accepted(4, b, right(b), 2))
    const result = press(game, history)
    expect(result.skipped).toBe(true)
    expect(moves().at(-1)!.action).toEqual({ kind: 'clear', cell: a })
    expect(at(game, b)).toBe(right(b))
  })

  test('nothing left of mine: no move is sent', () => {
    const game = playing('coop')
    const history = enter(game, set(a, right(a)))
    socket().say(accepted(2, a, wrong(a), 1))
    const sent = moves().length
    const result = press(game, history)
    expect(result).toMatchObject({ targets: null, skipped: true })
    expect(moves()).toHaveLength(sent)
  })

  test('also when the partner moves while the undo waits its turn', () => {
    const game = playing('coop')
    const history = enter(game, set(a, right(a)))
    game.move(set(c, right(c)))
    wait(100)
    // Pressed while c is unanswered, so it is queued behind it.
    const result = undo(history, game.get().board!, game.isWrong, game)
    game.restore(result.targets!, result.since)
    socket().say(accepted(2, a, wrong(a), 1))
    answer(3, 2)
    wait(200)
    expect(moves()).toHaveLength(2)
    expect(at(game, a)).toBe(wrong(a))
    expect(game.get().pending).toBe(0)
  })

  test('a change found only in the state after a reconnect counts too', () => {
    const game = playing('coop')
    const history = enter(game, set(a, right(a)))
    socket().drop()
    wait(RETRY_MS[0])
    socket().open()
    const next = state('coop', { seq: 3 })
    next.board!.grid = next.board!.grid.slice(0, a) + right(a) + next.board!.grid.slice(a + 1)
    next.entered_by![a] = 'p2'
    socket().say(joined('coop'), next)
    expect(press(game, history).targets).toBeNull()
  })
})

describe('the other player', () => {
  test('cursor is sent sparingly, and again when they return', () => {
    const game = playing('coop')
    wait(1_000)
    for (const cell of [1, 2, 3, 4, 5]) game.cursor(cell)
    wait(1_000)
    expect(socket().of('cursor').map((m) => m.cell)).toEqual([1, 5])
    socket().say({ type: 'player_reconnected', player_id: 'p2' })
    wait(1_000)
    expect(socket().of('cursor').map((m) => m.cell)).toEqual([1, 5, 5])
    socket().say({ type: 'partner_cursor', player_id: 'p2', cell: 7 })
    expect(game.get().partnerCell).toBe(7)
    socket().say({ type: 'player_left', player_id: 'p2' })
    expect(game.get().partnerCell).toBeNull()
    expect(game.get().event?.kind).toBe('partner-left')
  })

  test('no cursor in a race', () => {
    const game = playing('race')
    game.cursor(3)
    wait(1_000)
    expect(socket().of('cursor')).toEqual([])
  })

  test('their progress in a race', () => {
    const game = playing('race')
    socket().say({ type: 'opponent_progress', player_id: 'p2', filled_cells: 3, mistakes: 1 })
    expect(game.get().opponent).toEqual({ filled: 3, mistakes: 1 })
  })

  test('leaving before the start frees the seat', () => {
    const game = create()
    socket().open()
    socket().say(joined('race'), waiting('race'))
    socket().say({ type: 'player_quit', player_id: 'p2' })
    expect(game.get().players.map((p) => p.player_id)).toEqual(['p1'])
    socket().say({ type: 'player_joined', player: player('p2', 'Cat') })
    expect(game.get().players).toHaveLength(2)
  })
})

describe('the end', () => {
  const results = BOTH.map((p, i) => ({
    player_id: p.player_id,
    outcome: i ? ('lost' as const) : ('won' as const),
    duration_ms: i ? null : 61_000,
    filled_cells: 40,
    mistakes: 0,
  }))

  test('keeps the results and the time, and drops unsent moves', () => {
    const game = playing('race')
    game.move(set(a, right(a)))
    wait(61_000)
    socket().say({ type: 'finished', status: 'finished', results, xp: null })
    expect(game.get()).toMatchObject({ status: 'finished', pending: 0, results })
    expect(game.get().elapsedMs).toBeGreaterThanOrEqual(61_000)
  })

  test('a rematch is asked, offered and ready', () => {
    const game = playing('race')
    socket().say({ type: 'finished', status: 'finished', results, xp: null })
    socket().say({ type: 'rematch_requested', player_id: 'p2' })
    expect(game.get().rematch.theirs).toBe(true)
    game.askRematch()
    expect(socket().of('rematch')).toHaveLength(1)
    socket().say({ type: 'rematch_ready', game_id: 'g2', join_code: 'XYZ234' })
    expect(game.get().rematch).toMatchObject({ mine: true, ready: { gameId: 'g2' } })
  })

  test('no rematch once the other left', () => {
    const game = playing('race')
    socket().say({ type: 'finished', status: 'finished', results, xp: null })
    socket().say({ type: 'player_quit', player_id: 'p2' })
    expect(game.get().rematch.gone).toBe(true)
    game.askRematch()
    expect(socket().of('rematch')).toEqual([])
  })
})
