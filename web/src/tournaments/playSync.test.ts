import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import type { MoveAction } from '../contract/rest'
import { RETRY_MS } from '../game/line'
import { fail, stubServer } from '../test-server'
import {
  BASE,
  emptiesOf,
  fakeTournament,
  rightAt,
  wrongAt,
  type Options,
} from '../test-tournament'
import { createPlaySync, playTransport } from './playSync'
import { resetClock, serverNow } from './serverClock'

beforeEach(() => {
  vi.useFakeTimers()
  resetClock()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const MOVES = `POST ${BASE}/moves`
const SKIP = `POST ${BASE}/skip`
const PLAY = `GET ${BASE}/play`

const wait = (ms = 0) => vi.advanceTimersByTimeAsync(ms)
const set = (cell: number, digit: number): MoveAction => ({ kind: 'set', cell, digit })
/** The empty cell that is left with `left: 1`. */
const LAST = emptiesOf(1).length - 1

async function setup(options: Options = {}) {
  const fake = fakeTournament(options)
  const server = stubServer({ ...fake.routes })
  const transport = playTransport('t1')
  let id = 0
  const sync = createPlaySync(await transport.get(), transport, () => `move-000${++id}`)
  const online = () => Object.assign(server.routes, fake.routes)
  const offline = (call: string) => void (server.routes[call] = 'offline')
  const right = (i: number, number = 1) => {
    const cell = emptiesOf(number)[i]
    return sync.move(number, set(cell, rightAt(number, cell)))
  }
  const sentMoves = () =>
    server.calls(MOVES).map((s) => s.body as { move_id: string; puzzle_number: number })
  return { fake, server, sync, online, offline, right, sentMoves }
}

test('the server’s clock decides how much time is left', async () => {
  const { sync } = await setup({ skew: 90_000, startsIn: -60_000, length: 10 * 60_000 })
  expect(serverNow()).toBe(Date.now() + 90_000)
  expect(sync.get().endsAt - serverNow()).toBe(9 * 60_000)
})

test('no move is taken after the end by the server’s clock, also with a slow own clock', async () => {
  const { right } = await setup({ skew: 90_000, startsIn: -60_000, length: 10 * 60_000 })
  await wait(9 * 60_000)
  expect(right(0)).toBe(false)
})

test('moves go one at a time, and a lost one is sent again with the same id', async () => {
  const { sync, right, offline, online, sentMoves, fake } = await setup()
  offline(MOVES)
  right(0)
  right(1)
  await wait()
  expect(sync.get()).toMatchObject({ pending: 2, connection: 'retrying' })
  expect(sync.get().board!.grid[emptiesOf(1)[1]]).not.toBe('0')
  expect(sentMoves()).toHaveLength(1)
  online()
  await wait(RETRY_MS[0])
  expect(sync.get()).toMatchObject({ pending: 0, connection: 'ok' })
  expect(sentMoves().map((m) => m.move_id)).toEqual(['move-0001', 'move-0001', 'move-0002'])
  expect(sentMoves().every((m) => m.puzzle_number === 1)).toBe(true)
  expect(fake.board().grid[emptiesOf(1)[1]]).not.toBe('0')
})

test('a wrong digit freezes, and what waited is sent when the freeze is over', async () => {
  const { sync, right, sentMoves } = await setup()
  const cell = emptiesOf(1)[0]
  sync.move(1, set(cell, wrongAt(1, cell)))
  right(1)
  await wait()
  expect(sync.get().lockedUntil).toBe(Date.now() + 10_000)
  expect(sync.get().board!.wrong_cells).toEqual([cell])
  expect(right(2)).toBe(false)
  expect(sync.skip(1)).toBe(false)
  await wait(9_000)
  expect(sentMoves()).toHaveLength(1)
  await wait(1_100)
  expect(sentMoves()).toHaveLength(2)
  expect(sync.get().pending).toBe(0)
  expect(right(2)).toBe(true)
})

test('a solve brings the next puzzle, and moves still waiting never land on it', async () => {
  const { sync, right, offline, online, sentMoves } = await setup({ left: 1 })
  offline(MOVES)
  right(LAST) // solves puzzle 1
  sync.move(1, { kind: 'clear', cell: emptiesOf(1)[0] })
  await wait()
  online()
  await wait(RETRY_MS[0])
  expect(sync.get()).toMatchObject({ number: 2, solved: 1, pending: 0 })
  expect(sentMoves().map((m) => m.puzzle_number)).toEqual([1, 1])
  // A move meant for the puzzle that is gone is not taken at all.
  expect(sync.move(1, set(0, 1))).toBe(false)
})

test('moves that arrive after the end do not count, and it is said how many', async () => {
  const { sync, right, offline, online, fake } = await setup()
  fake.endIn(5_000)
  sync.refresh()
  await wait()
  offline(MOVES)
  right(0)
  right(1)
  await wait(20_000)
  expect(sync.get().pending).toBe(2)
  online()
  sync.retryNow()
  await wait()
  expect(sync.get()).toMatchObject({ pending: 0, late: 2, status: 'ended' })
})

test('a move the server had before the end still counts when its answer was lost', async () => {
  const { sync, right, fake, server, online } = await setup({ left: 1 })
  server.routes[MOVES] = (body) => {
    fake.move(body)
    return 'offline'
  }
  right(LAST)
  await wait()
  fake.endIn(0)
  online()
  sync.retryNow()
  await wait()
  expect(sync.get()).toMatchObject({ pending: 0, late: 0, solved: 1 })
})

test('playing elsewhere: the puzzle is loaded again and the old moves are dropped', async () => {
  const { sync, right, fake } = await setup()
  fake.skipElsewhere()
  right(0)
  right(1)
  await wait()
  expect(sync.get()).toMatchObject({ number: 2, pending: 0, moved: true })
})

describe('skipping', () => {
  test('is sent until it is answered, and skips only once', async () => {
    const { sync, offline, online, server, fake } = await setup()
    offline(SKIP)
    expect(sync.skip(1)).toBe(true)
    await wait()
    expect(sync.get()).toMatchObject({ skipping: true, number: 1 })
    expect(sync.move(1, set(emptiesOf(1)[0], 1))).toBe(false)
    online()
    await wait(RETRY_MS[0])
    expect(sync.get()).toMatchObject({ skipping: false, number: 2, solved: 0 })
    expect(fake.number()).toBe(2)
    expect(server.calls(SKIP).map((s) => s.body)).toEqual([
      { puzzle_number: 1 },
      { puzzle_number: 1 },
    ])
  })

  test('waits ten minutes before the next one', async () => {
    const { sync } = await setup()
    sync.skip(1)
    await wait()
    expect(sync.get().skipAt).toBe(Date.now() + 10 * 60_000)
    expect(sync.skip(2)).toBe(false)
    await wait(10 * 60_000)
    expect(sync.skip(2)).toBe(true)
  })

  test('a refusal by the server ends the try', async () => {
    const { sync, server } = await setup()
    server.routes[SKIP] = fail(409, 'skip_not_ready')
    sync.skip(1)
    await wait()
    expect(sync.get().skipping).toBe(false)
    expect(server.calls(SKIP)).toHaveLength(1)
  })
})

test('after the last puzzle nothing more is taken', async () => {
  const { sync, right } = await setup({ puzzles: 1, left: 1 })
  right(LAST)
  await wait()
  expect(sync.get()).toMatchObject({ allSolved: true, solved: 1 })
  expect(sync.move(1, set(0, 1))).toBe(false)
})

test('signed out stops everything until tried again', async () => {
  const { sync, right, server, online } = await setup()
  server.routes[MOVES] = fail(401, 'unauthorized')
  right(0)
  await wait(60_000)
  expect(sync.get().halted).toBe('signed-out')
  expect(server.calls(MOVES)).toHaveLength(1)
  online()
  sync.retryNow()
  await wait()
  expect(sync.get()).toMatchObject({ halted: null, pending: 0 })
  expect(server.calls(PLAY).length).toBeGreaterThan(1)
})
