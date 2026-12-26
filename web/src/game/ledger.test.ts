import { describe, expect, test } from 'vitest'
import { emptyHistory, record, undo } from '../board/moves'
import { empties, puzzle, right, set, wrong } from '../test-game'
import type { BoardState, CellState } from '../contract/rest'
import * as ledgers from './ledger'

const board: BoardState = { puzzle, grid: puzzle, notes: Array(81).fill(0), wrong_cells: [] }
const [a, b] = empties
const cellState = (cell: number, digit: number, bad = false): CellState => ({
  cell,
  digit,
  notes: 0,
  wrong: bad,
})
const answer = (moveId: string, seq: number, changes: CellState[], filledCells: number) => ({
  moveId,
  seq,
  changes,
  filledCells,
})

const queued = () => {
  let ledger = ledgers.createLedger(board, 0)
  ledger = ledgers.push(ledger, { id: 'm1', action: set(a, right(a)) })
  return ledgers.push(ledger, { id: 'm2', action: set(b, right(b)) })
}

test('the view shows unanswered moves on top of what is confirmed', () => {
  const ledger = queued()
  expect(ledgers.view(ledger).grid[a]).toBe(String(right(a)))
  expect(ledger.confirmed.grid[a]).toBe('0')
})

test('an answer in order is applied, and only its move leaves the queue', () => {
  const { ledger, verdict } = ledgers.accept(queued(), answer('m1', 1, [cellState(a, right(a))], 1))
  expect(verdict).toBe('applied')
  expect(ledger.seq).toBe(1)
  expect(ledger.pending).toHaveLength(1)
  expect(ledger.confirmed.grid[a]).toBe(String(right(a)))
})

test('an old answer changes nothing', () => {
  const first = ledgers.accept(queued(), answer('m1', 1, [cellState(a, right(a))], 1)).ledger
  const again = ledgers.accept(first, answer('m1', 1, [cellState(a, 0)], 0))
  expect(again.verdict).toBe('old')
  expect(again.ledger.confirmed.grid[a]).toBe(String(right(a)))
})

test.each([
  ['a move was missed', answer('m1', 3, [cellState(a, right(a))], 1)],
  ['the count of filled cells differs', answer('m1', 1, [cellState(a, right(a))], 5)],
  ['the cell is not as expected', answer('m1', 1, [cellState(a, wrong(a))], 1)],
])('asks for a reload when %s', (_, reply) => {
  expect(ledgers.accept(queued(), reply).verdict).toBe('diverged')
})

test("someone else's move joins the confirmed board and ours stay pending", () => {
  const theirs = answer('theirs', 1, [cellState(b, right(b))], 1)
  const { ledger, verdict } = ledgers.accept(queued(), theirs)
  expect(verdict).toBe('applied')
  expect(ledger.pending).toHaveLength(2)
})

test('wrongness comes only with answers', () => {
  let ledger = ledgers.push(ledgers.createLedger(board, 0), { id: 'm', action: set(a, wrong(a)) })
  expect(ledgers.view(ledger).wrong_cells).toEqual([])
  ledger = ledgers.accept(ledger, answer('m', 1, [cellState(a, wrong(a), true)], 1)).ledger
  expect(ledgers.view(ledger).wrong_cells).toEqual([a])
  expect(ledgers.isKnownWrong(ledger, a, wrong(a))).toBe(true)
})

describe('an undo waits to learn what is wrong', () => {
  // A digit, then another over it, then undo: all before the server has said anything.
  function undoneEarly() {
    let ledger = ledgers.createLedger(board, 0)
    let history = emptyHistory
    for (const [id, action] of [
      ['m1', set(a, wrong(a))],
      ['m2', set(a, right(a))],
    ] as const) {
      history = record(history, ledgers.view(ledger), action)
      ledger = ledgers.push(ledger, { id, action })
    }
    return ledgers.push(ledger, { targets: undo(history, ledgers.view(ledger)).targets! })
  }

  test('and then does not put a wrong digit back', () => {
    let ledger = undoneEarly()
    ledger = ledgers.accept(ledger, answer('m1', 1, [cellState(a, wrong(a), true)], 1)).ledger
    ledger = ledgers.accept(ledger, answer('m2', 2, [cellState(a, right(a))], 1)).ledger
    expect(ledgers.view(ledger).grid[a]).toBe('0')
    ledger = ledgers.expand(ledger, () => 'u')
    expect(ledger.pending).toEqual([{ id: 'u', action: { kind: 'clear', cell: a } }])
  })

  test('but does put back a digit the server let pass', () => {
    let ledger = undoneEarly()
    ledger = ledgers.accept(ledger, answer('m1', 1, [cellState(a, wrong(a))], 1)).ledger
    ledger = ledgers.accept(ledger, answer('m2', 2, [cellState(a, right(a))], 1)).ledger
    expect(ledgers.expand(ledger, () => 'u').pending).toEqual([
      { id: 'u', action: set(a, wrong(a)) },
    ])
  })
})
