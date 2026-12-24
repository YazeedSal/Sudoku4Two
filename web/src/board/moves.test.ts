import { describe, expect, test } from 'vitest'
import type { BoardState, MoveAction } from '../contract/rest'
import { noteBit, remainingCounts } from './cells'
import { applyAction, emptyHistory, record, redo, undo, type History } from './moves'

const blank: BoardState = {
  puzzle: '5' + '0'.repeat(80),
  grid: '5' + '0'.repeat(80),
  notes: Array<number>(81).fill(0),
  wrong_cells: [],
}

const set = (cell: number, digit: number): MoveAction => ({ kind: 'set', cell, digit })
const note = (cell: number, digit: number): MoveAction => ({ kind: 'toggle_note', cell, digit })

/** Plays moves as a player would, keeping the history. */
function play(actions: MoveAction[], start = blank) {
  let board = start
  let history: History = emptyHistory
  for (const action of actions) {
    history = record(history, board, action)
    board = applyAction(board, action)
  }
  return { board, history }
}

function travel(step: typeof undo, board: BoardState, history: History) {
  const result = step(history, board)
  return { board: result.actions.reduce(applyAction, board), ...result }
}

test('givens cannot be changed', () => {
  expect(applyAction(blank, set(0, 3))).toBe(blank)
  expect(applyAction(blank, note(0, 3))).toBe(blank)
  expect(applyAction(blank, { kind: 'clear', cell: 0 })).toBe(blank)
})

test('entering a digit removes that note from row, column and box only', () => {
  const peers = [2, 19, 73] // 2: same row and box, 19: same box and column, 73: same column
  const { board } = play([...peers, 40].map((cell) => note(cell, 7)).concat(set(1, 7)))
  expect(peers.map((cell) => board.notes[cell])).toEqual([0, 0, 0])
  expect(board.notes[40]).toBe(noteBit(7))
})

test('a filled cell takes no notes', () => {
  const { board } = play([set(1, 7)])
  expect(applyAction(board, note(1, 2))).toBe(board)
})

test('digits marked wrong do not count as placed', () => {
  expect(remainingCounts(blank)[4]).toBe(8)
  expect(remainingCounts({ ...play([set(1, 5)]).board, wrong_cells: [1] })[4]).toBe(8)
})

describe('undo and redo are ordinary moves', () => {
  test('a digit, with the notes it removed', () => {
    const before = play([note(1, 7), note(1, 2), note(2, 7)])
    const after = play([note(1, 7), note(1, 2), note(2, 7), set(1, 7)])

    const undone = travel(undo, after.board, after.history)
    expect(undone.board).toEqual(before.board)
    expect(travel(redo, undone.board, undone.history).board).toEqual(after.board)
  })

  test('a single note', () => {
    const { board, history } = play([note(1, 2)])
    const undone = travel(undo, board, history)
    expect(undone.actions).toEqual([note(1, 2)])
    expect(undone.board).toEqual(blank)
  })

  test('an erased digit', () => {
    const { board, history } = play([set(1, 7), { kind: 'clear', cell: 1 }])
    expect(travel(undo, board, history).board.grid[1]).toBe('7')
  })

  test('replacing a digit keeps notes added after the first one', () => {
    // A 3 is noted beside the 3 already entered; bringing that 3 back must not remove it.
    const actions = [set(1, 3), note(2, 3), set(1, 4)]
    const { board, history } = play(actions)
    expect(travel(undo, board, history).board).toEqual(play(actions.slice(0, 2)).board)
  })

  test('a new move drops what could be redone', () => {
    const first = play([set(1, 7)])
    const undone = travel(undo, first.board, first.history)
    expect(record(undone.history, undone.board, set(2, 4)).redo).toEqual([])
  })

  test('a digit marked wrong is never put back', () => {
    const { board, history } = play([set(1, 7)])
    const marked = { ...board, wrong_cells: [1] }

    const undone = travel(undo, marked, history)
    expect(undone.board.grid[1]).toBe('0')
    expect(undone.history.redo).toEqual([])

    const replaced = record(history, marked, set(1, 4))
    const restored = travel(undo, applyAction(marked, set(1, 4)), replaced)
    expect(restored.board.grid[1]).toBe('0')
  })
})
