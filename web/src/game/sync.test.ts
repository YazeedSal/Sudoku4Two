import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import { emptyHistory, record, undo } from '../board/moves'
import type { ErrorCode, MoveAction, SoloGame, SoloMoveResponse } from '../contract/rest'
import { empties, fakeGame, right, set, wrong } from '../test-game'
import type { Reply } from '../test-server'
import {
  createSoloSync,
  MAX_PENDING,
  RETRY_MS,
  SLOW_AFTER_MS,
  timeOn,
  type Transport,
} from './sync'

beforeEach(() => void vi.useFakeTimers())
afterEach(() => void vi.useRealTimers())

const [a, b, c, d] = empties

type Fault = 'offline' | 'lost' | 'hold' | ApiError

/** The fake server behind a connection that can fail in chosen ways. */
function setup(options: Parameters<typeof fakeGame>[0] = {}) {
  const server = fakeGame(options)
  const faults: Fault[] = []
  const log: string[] = []
  const ids: string[] = []
  const held: (() => void)[] = []
  let open = 0
  let most = 0

  function call<T>(name: string, run: () => Reply): Promise<T> {
    log.push(name)
    const fault = faults.shift()
    const reply = (): T => {
      const { status, body } = run()
      if (status >= 400) {
        const { code, message } = (body as { error: { code: ErrorCode; message: string } }).error
        throw new ApiError(code, message, status)
      }
      return body as T
    }
    const lost = () => new ApiError('network_error', 'no reply')
    open += 1
    most = Math.max(most, open)
    const result = (async () => {
      if (fault instanceof ApiError) throw fault
      if (fault === 'offline') throw lost()
      if (fault === 'hold') await new Promise<void>((resolve) => held.push(resolve))
      const value = reply()
      if (fault === 'lost') throw lost()
      return value
    })()
    return result.finally(() => (open -= 1))
  }

  const transport: Transport = {
    hint: () => call('hint', server.hint),
    move: (id, action) => {
      ids.push(id)
      return call<SoloMoveResponse>(`move ${action.kind} ${action.cell}`, () =>
        server.move({ move_id: id, action }),
      )
    },
    get: () => call<SoloGame>('get', server.get),
    pause: () => call<SoloGame>('pause', server.pause),
    resume: () => call<SoloGame>('resume', server.resume),
  }
  let n = 0
  const sync = createSoloSync(server.view(), transport, () => `m${++n}`)
  return { server, sync, faults, log, ids, held, most: () => most }
}

const tick = (ms = 0) => vi.advanceTimersByTimeAsync(ms)

test('moves show at once and are sent one at a time, in order', async () => {
  const { sync, log, held, faults, most } = setup()
  faults.push('hold')
  sync.move(set(a, right(a)))
  sync.move(set(b, right(b)))
  sync.move(set(c, right(c)))
  expect([a, b, c].map((cell) => sync.get().board.grid[cell])).toEqual(
    [a, b, c].map((cell) => String(right(cell))),
  )
  expect(sync.get().pending).toBe(3)
  await tick()
  expect(log).toEqual([`move set ${a}`])
  held[0]()
  await tick()
  expect(log).toEqual([a, b, c].map((cell) => `move set ${cell}`))
  expect(sync.get().pending).toBe(0)
  expect(most()).toBe(1)
})

test('a lost reply is asked again with the same id and applied once', async () => {
  const { sync, server, faults, ids } = setup()
  faults.push('lost')
  sync.move({ kind: 'toggle_note', cell: a, digit: 4 })
  await tick()
  expect(sync.get().connection).toBe('retrying')
  expect(sync.get().board.notes[a]).toBe(8)
  await tick(RETRY_MS[0])
  expect(ids).toEqual(['m1', 'm1'])
  expect(server.view().seq).toBe(1)
  expect(server.view().board.notes[a]).toBe(8)
  expect(sync.get()).toMatchObject({ connection: 'ok', pending: 0 })
})

test('waits longer between tries, keeping every move, and retries at once on request', async () => {
  const { sync, server, faults, log } = setup()
  faults.push('offline', 'offline', 'offline')
  sync.move(set(a, right(a)))
  await tick()
  sync.move(set(b, right(b)))
  await tick(RETRY_MS[0])
  await tick(RETRY_MS[1] - 1)
  expect(log).toHaveLength(2)
  await tick(1)
  expect(log).toHaveLength(3)
  sync.retryNow()
  await tick()
  expect(server.view().seq).toBe(2)
})

test('rate limits are respected', async () => {
  const { sync, faults, log } = setup()
  faults.push(new ApiError('rate_limited', '', 429, [], 30))
  sync.move(set(a, right(a)))
  await tick(29_000)
  expect(log).toHaveLength(1)
  await tick(1_000)
  expect(log).toHaveLength(2)
})

test('a slow answer is mentioned', async () => {
  const { sync, faults, held } = setup()
  faults.push('hold')
  sync.move(set(a, right(a)))
  await tick(SLOW_AFTER_MS)
  expect(sync.get().connection).toBe('slow')
  held[0]()
  await tick()
  expect(sync.get().connection).toBe('ok')
})

test('a move made elsewhere shows as a gap, and the game is loaded again', async () => {
  const { sync, server, log } = setup()
  server.elsewhere(set(d, right(d)))
  sync.move(set(a, right(a)))
  await tick()
  expect(log).toEqual([`move set ${a}`, 'get'])
  expect(sync.get().board.grid[d]).toBe(String(right(d)))
  expect(sync.get().board.grid[a]).toBe(String(right(a)))
})

test('a refused move is dropped, the game reloaded and the rest sent', async () => {
  const { sync, server, log, faults } = setup()
  faults.push(new ApiError('cell_filled', '', 409))
  sync.move({ kind: 'toggle_note', cell: a, digit: 1 })
  sync.move(set(b, right(b)))
  await tick()
  expect(log).toEqual([`move toggle_note ${a}`, 'get', `move set ${b}`])
  expect(sync.get().board.notes[a]).toBe(0)
  expect(server.view().board.grid[b]).toBe(String(right(b)))
})

test('a game abandoned elsewhere ends here, without the unsent moves', async () => {
  const { sync, server } = setup()
  server.abandon()
  sync.move(set(a, right(a)))
  sync.move(set(b, right(b)))
  await tick()
  expect(sync.get()).toMatchObject({ status: 'abandoned', pending: 0 })
  expect(sync.get().board.grid[a]).toBe('0')
})

test('the third mistake ends the game and drops what came after', async () => {
  const { sync, server } = setup()
  for (const cell of [a, b, c, d]) sync.move(set(cell, wrong(cell)))
  await tick()
  expect(sync.get()).toMatchObject({ status: 'failed', mistakes: 3, pending: 0 })
  expect(sync.get().board.grid[d]).toBe('0')
  expect(server.view().seq).toBe(3)
})

test.each([
  ['unauthorized', 401, 'signed-out'],
  ['not_found', 404, 'not-found'],
  ['forbidden', 403, 'refused'],
] as const)('%s stops the sending but keeps the move', async (code, status, halted) => {
  const { sync, faults, log, server } = setup()
  faults.push(new ApiError(code, '', status))
  sync.move(set(a, right(a)))
  await tick(60_000)
  expect(sync.get()).toMatchObject({ halted, pending: 1 })
  expect(log).toHaveLength(1)
  expect(sync.move(set(b, right(b)))).toBe(false)
  sync.retryNow()
  await tick()
  expect(server.view().seq).toBe(1)
})

test('the queue has a limit', async () => {
  const { sync, faults } = setup()
  faults.push('hold')
  for (let i = 0; i < MAX_PENDING; i++) {
    expect(sync.move({ kind: 'toggle_note', cell: a, digit: 1 })).toBe(true)
  }
  expect(sync.move({ kind: 'toggle_note', cell: a, digit: 1 })).toBe(false)
  expect(sync.get().full).toBe(true)
})

test('pausing waits for the unsent moves, and resuming comes before new ones', async () => {
  const { sync, server, log, faults } = setup()
  faults.push('offline')
  sync.move(set(a, right(a)))
  await tick()
  sync.setPaused(true)
  expect(sync.move(set(b, right(b)))).toBe(false)
  await tick(RETRY_MS[0])
  expect(log).toEqual([`move set ${a}`, `move set ${a}`, 'pause'])
  expect(server.view().paused).toBe(true)
  sync.setPaused(false)
  sync.move(set(b, right(b)))
  await tick()
  expect(log.slice(3)).toEqual(['resume', `move set ${b}`])
})

test('a pause made elsewhere covers the game, and resuming sends the move', async () => {
  const { sync, server } = setup()
  server.pauseElsewhere()
  sync.move(set(a, right(a)))
  await tick()
  expect(sync.get()).toMatchObject({ paused: true, pending: 1 })
  sync.setPaused(false)
  await tick()
  expect(server.view().board.grid[a]).toBe(String(right(a)))
})

test('time follows the server and counts on only while running', async () => {
  const { sync, server } = setup()
  const shown = () => timeOn(sync.get().timer, Date.now())
  await tick(5_000)
  expect(shown()).toBe(5_000)
  server.pass(7_000)
  sync.refresh()
  await tick()
  expect(shown()).toBe(7_000)
  sync.setPaused(true)
  await tick(60_000)
  expect(shown()).toBe(7_000)
  sync.setPaused(false)
  await tick(2_000)
  expect(shown()).toBe(9_000)
  // As the server does, never more than five minutes past its last word.
  await tick(3_600_000)
  expect(shown()).toBeLessThanOrEqual(7_000 + 300_000)
})

test.each([false, true])('undo before the answer (mistakes shown: %s)', async (showMistakes) => {
  const { sync, server, faults, held } = setup({ showMistakes })
  faults.push('hold')
  let history = emptyHistory
  const play = (action: MoveAction) => {
    history = record(history, sync.get().board, action)
    sync.move(action)
  }
  play(set(a, wrong(a)))
  play(set(a, right(a)))
  sync.restore(undo(history, sync.get().board).targets!)
  held[0]?.()
  await tick()
  // Shown, the wrong digit stays gone and costs nothing more. Hidden, nobody may know.
  expect(server.view().board.grid[a]).toBe(showMistakes ? '0' : String(wrong(a)))
  expect(server.view().mistakes).toBe(showMistakes ? 1 : null)
  expect(sync.get().board.grid[a]).toBe(server.view().board.grid[a])
})

test('a hint is asked for only after the moves made before it', async () => {
  const { sync, log, held, faults } = setup()
  faults.push('hold')
  sync.move(set(a, right(a)))
  sync.requestHint()
  await tick()
  expect(log).toEqual([`move set ${a}`])
  expect(sync.get().hintPending).toBe(true)
  held[0]()
  await tick()
  expect(log).toEqual([`move set ${a}`, 'hint'])
  expect(sync.get()).toMatchObject({ hintPending: false, hintsUsed: 1 })
  expect(sync.get().hint?.grid).toBe(sync.get().board.grid)
})

test('a lost hint is asked again and counted once', async () => {
  const { sync, server, faults, log } = setup()
  faults.push('lost')
  sync.requestHint()
  await tick()
  await tick(RETRY_MS[0])
  expect(log).toEqual(['hint', 'hint'])
  expect(sync.get().hintsUsed).toBe(1)
  expect(server.view().hints_used).toBe(1)
})

test('a digit entered while a hint is on its way cancels it', async () => {
  const { sync, held, faults } = setup()
  faults.push('hold')
  sync.requestHint()
  await tick()
  sync.move(set(a, right(a)))
  expect(sync.get().hintPending).toBe(false)
  held[0]()
  await tick()
  expect(sync.get()).toMatchObject({ hint: null, pending: 0, hintsUsed: 1 })
})

test('a hint goes when a digit changes, not when a note does', async () => {
  const { sync } = setup()
  sync.requestHint()
  await tick()
  sync.move({ kind: 'toggle_note', cell: a, digit: 3 })
  expect(sync.get().hint).not.toBeNull()
  sync.move(set(a, right(a)))
  expect(sync.get().hint).toBeNull()
})

test.each(['rate_limited', 'internal_error'] as const)(
  'a hint refused with %s is given up, and moves are not held up',
  async (code) => {
    const { sync, faults, log } = setup()
    faults.push(new ApiError(code, 'no', code === 'rate_limited' ? 429 : 500, [], 60))
    sync.requestHint()
    await tick()
    expect(sync.get()).toMatchObject({ hintPending: false, connection: 'ok' })
    expect((sync.get().hintError as ApiError).code).toBe(code)
    sync.move(set(a, right(a)))
    await tick()
    expect(log).toEqual(['hint', `move set ${a}`])
  },
)

test('a game changed elsewhere is loaded before the hint is shown', async () => {
  const { sync, server, log } = setup()
  server.elsewhere(set(b, right(b)))
  sync.requestHint()
  await tick()
  expect(log).toEqual(['hint', 'get', 'hint'])
  expect(sync.get().hint?.grid[b]).toBe(String(right(b)))
  expect(sync.get().hintsUsed).toBe(1)
})

test('pausing gives up a hint on its way', async () => {
  const { sync, held, faults } = setup()
  faults.push('hold')
  sync.requestHint()
  await tick()
  sync.setPaused(true)
  held[0]()
  await tick()
  expect(sync.get()).toMatchObject({ hint: null, hintPending: false })
})

test('a game that hides mistakes asks for no hint', async () => {
  const { sync, log } = setup({ showMistakes: false })
  sync.requestHint()
  await tick()
  expect(log).toEqual([])
})
