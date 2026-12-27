import { beforeEach, expect, test } from 'vitest'
import type { SoloSync } from '../game/sync'
import { createSoloSync } from '../game/sync'
import { fail, ok, stubServer } from '../test-server'
import { emptyDevice, empties, offlineLevel, puzzle, solution } from './fixtures'
import { beginAttempt, localTransport, restartAttempt, viewOf } from './game'
import { sendResults, waitingUntil } from './outbox'
import {
  addLevels,
  getLevel,
  listLevels,
  listResults,
  removeLevels,
  removePlayer,
  type Owner,
} from './store'

const SEND = 'POST /api/offline/results'
const SAM: Owner = { user_id: 'u1', display_name: 'sam', is_guest: false }
const XP = {
  amount: 20,
  parts: [{ kind: 'solved', xp: 20 }],
  level_before: 1,
  level_after: 1,
}

beforeEach(() => emptyDevice('u1', 'u2'))

const right = (cell: number) => Number(solution[cell])
const wrong = (cell: number, offset = 0) => ((right(cell) + offset) % 9) + 1

async function open(levelId = 'L1', showMistakes = true, owner = SAM) {
  const level = (await beginAttempt(owner.user_id, levelId, showMistakes))!
  const { id } = level.attempt!
  return createSoloSync(viewOf(level), localTransport(owner, levelId, id))
}

const settled = (sync: SoloSync) =>
  new Promise<void>((resolve) => {
    const check = () => {
      if (sync.get().pending === 0) resolve()
    }
    sync.subscribe(check)
    check()
  })

/** Waits until something is true of the game. */
const until = (sync: SoloSync, holds: () => boolean) =>
  new Promise<void>((resolve) => {
    const check = () => holds() && resolve()
    sync.subscribe(check)
    check()
  })

async function solveIt(sync: SoloSync) {
  for (const cell of empties) sync.move({ kind: 'set', cell, digit: right(cell) })
  await until(sync, () => sync.get().status === 'finished')
  await settled(sync)
}

test('a downloaded level keeps its game when it is downloaded again', async () => {
  await addLevels('u1', [offlineLevel(1), offlineLevel(2)])
  const sync = await open()
  sync.move({ kind: 'set', cell: empties[0], digit: right(empties[0]) })
  await settled(sync)
  await addLevels('u1', [offlineLevel(1)])
  const level = await getLevel('u1', 'L1')
  expect(level!.attempt!.grid[empties[0]]).toBe(solution[empties[0]])
  expect((await listLevels('u1')).map((other) => other.number)).toEqual([1, 2])
  expect(await listLevels('u2')).toEqual([])
})

test('an unfinished game goes on where it was, also after closing', async () => {
  await addLevels('u1', [offlineLevel(1)])
  const first = await open()
  first.move({ kind: 'set', cell: empties[0], digit: wrong(empties[0]) })
  first.move({ kind: 'toggle_note', cell: empties[1], digit: 4 })
  await settled(first)
  first.dispose()

  const again = await open()
  expect(again.get().board.grid[empties[0]]).toBe(String(wrong(empties[0])))
  expect(again.get().board.notes[empties[1]]).toBe(1 << 3)
  expect(again.get().board.wrong_cells).toEqual([empties[0]])
  expect(again.get().mistakes).toBe(1)
})

test('the third mistake ends the attempt, and nothing is to be sent', async () => {
  await addLevels('u1', [offlineLevel(1)])
  const sync = await open()
  for (const offset of [0, 1, 2]) {
    sync.move({ kind: 'set', cell: empties[0], digit: wrong(empties[0], offset) })
  }
  await until(sync, () => sync.get().status === 'failed')
  expect(sync.get().mistakes).toBe(3)
  expect(await listResults()).toEqual([])

  const fresh = await restartAttempt('u1', 'L1', true)
  expect(viewOf(fresh!)).toMatchObject({ status: 'active', mistakes: 0, board: { grid: puzzle } })
})

test('a game that hides mistakes says nothing of them and has no limit', async () => {
  await addLevels('u1', [offlineLevel(1)])
  const sync = await open('L1', false)
  for (const offset of [0, 1, 2, 3]) {
    sync.move({ kind: 'set', cell: empties[0], digit: wrong(empties[0], offset) })
  }
  await settled(sync)
  expect(sync.get()).toMatchObject({ status: 'active', mistakes: null })
  expect(sync.get().board.wrong_cells).toEqual([])
})

test('a solved game waits, is sent with its ticket, and leaves what it earned', async () => {
  await addLevels('u1', [offlineLevel(1)])
  await solveIt(await open())
  const [waiting] = await listResults()
  expect(waiting).toMatchObject({ userId: 'u1', ticket: 'ticket-1', grid: solution })

  const server = stubServer({ [SEND]: 'offline' })
  await sendResults('u1')
  expect(await listResults()).toHaveLength(1)

  server.routes[SEND] = ok({ result_id: waiting.resultId, game_id: 'g9', xp: XP })
  await sendResults('u1')
  expect(await listResults()).toEqual([])
  expect((await getLevel('u1', 'L1'))!.solved!.xp).toEqual(XP)
  const bodies = server.calls(SEND).map((sent) => sent.body)
  // The same every time, which is how the server counts it once.
  expect(bodies).toEqual([bodies[0], bodies[0]])
  expect(bodies[0]).toEqual({ ticket: 'ticket-1', result_id: waiting.resultId, grid: solution })
  await sendResults('u1')
  expect(server.calls(SEND)).toHaveLength(2)
})

test('a result is only ever sent for its own player, and survives removing the level', async () => {
  await addLevels('u1', [offlineLevel(1)])
  await solveIt(await open())
  await removeLevels('u1', ['L1'])
  const server = stubServer({})
  await sendResults('u2')
  expect(server.calls(SEND)).toEqual([])
  expect(await listResults()).toHaveLength(1)
})

test.each([
  [409, 'wrong_grid'],
  [404, 'not_found'],
] as const)('a result the server will never take stays, marked (%s %s)', async (status, code) => {
  await addLevels('u1', [offlineLevel(1)])
  await solveIt(await open())
  const server = stubServer({ [SEND]: fail(status, code) })
  await sendResults('u1')
  await sendResults('u1')
  expect(await listResults()).toMatchObject([{ refused: code }])
  expect(server.calls(SEND)).toHaveLength(1)
})

test('over the limit the results are kept and offered again later', async () => {
  await addLevels('u1', [offlineLevel(1), offlineLevel(2)])
  await solveIt(await open('L1'))
  await solveIt(await open('L2'))
  const server = stubServer({
    [SEND]: fail(429, 'limit_reached', [], { 'Retry-After': '3600' }),
  })
  await sendResults('u1')
  await sendResults('u1')
  expect(server.calls(SEND)).toHaveLength(1)
  expect((await listResults()).map((result) => result.refused)).toEqual([null, null])
  expect(waitingUntil('u1')).toBeGreaterThan(Date.now())
})

test('a deleted player leaves nothing behind', async () => {
  await addLevels('u1', [offlineLevel(1)])
  await solveIt(await open())
  await removePlayer('u1')
  expect(await listLevels('u1')).toEqual([])
  expect(await listResults()).toEqual([])
})
