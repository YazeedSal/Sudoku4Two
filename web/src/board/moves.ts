/**
 * Turns input into the contract's MoveActions. Nothing here knows the solution, so the
 * moves can go to a local game or to a server.
 */
import type { BoardState, CellIndex, Digit, MoveAction } from '../contract/rest'
import { arePeers, CELLS, digitAt, isGiven, noteBit, noteDigits, withDigit } from './cells'

/**
 * What a move does to the board, apart from judging it. Returns the same object when the
 * move changes nothing: a given, a note on a filled cell, or the digit already there.
 */
export function applyAction(board: BoardState, action: MoveAction): BoardState {
  const { cell } = action
  if (isGiven(board, cell)) return board
  const digit = digitAt(board.grid, cell)
  const notes = [...board.notes]
  const wrong_cells = board.wrong_cells.filter((other) => other !== cell)

  switch (action.kind) {
    case 'set': {
      if (digit === action.digit) return board
      notes[cell] = 0
      for (const other of CELLS) {
        if (arePeers(cell, other)) notes[other] &= ~noteBit(action.digit)
      }
      return { ...board, grid: withDigit(board.grid, cell, action.digit), notes, wrong_cells }
    }
    case 'clear': {
      if (digit === 0 && notes[cell] === 0) return board
      notes[cell] = 0
      return { ...board, grid: withDigit(board.grid, cell, 0), notes, wrong_cells }
    }
    case 'toggle_note': {
      if (digit !== 0) return board
      notes[cell] ^= noteBit(action.digit)
      return { ...board, notes }
    }
  }
}

export function digitAction(cell: CellIndex, digit: Digit, notesMode: boolean): MoveAction {
  return { kind: notesMode ? 'toggle_note' : 'set', cell, digit }
}

export interface CellValues {
  digit: number
  notes: number
}

/** One undoable step: every cell it touched. */
type Step = { cell: CellIndex; before: CellValues; after: CellValues }[]

export interface History {
  undo: Step[]
  redo: Step[]
}

export const emptyHistory: History = { undo: [], redo: [] }

const valuesAt = (board: BoardState, cell: CellIndex): CellValues => ({
  digit: digitAt(board.grid, cell),
  notes: board.notes[cell],
})

const same = (a: CellValues, b: CellValues) => a.digit === b.digit && a.notes === b.notes

/** Remembers a move about to be made on this board. A new move drops the redo steps. */
export function record(history: History, board: BoardState, action: MoveAction): History {
  const next = applyAction(board, action)
  if (next === board) return history
  const step: Step = CELLS.map((cell) => ({
    cell,
    // A digit marked wrong is never put back: that would cost another mistake.
    before: board.wrong_cells.includes(cell) ? { digit: 0, notes: 0 } : valuesAt(board, cell),
    after: valuesAt(next, cell),
  })).filter(({ before, after }) => !same(before, after))
  return { undo: step.length ? [...history.undo, step] : history.undo, redo: [] }
}

/** The values some cells are to have again: what an undo or a redo asks for. */
export type Targets = ReadonlyMap<CellIndex, CellValues>

/** Whether the server has said that this digit is wrong in this cell. */
export type IsWrong = (cell: CellIndex, digit: number) => boolean

const nothingKnown: IsWrong = () => false

/** A digit known to be wrong is never put back: its cell is emptied instead. */
export function safeTargets(targets: Targets, isWrong: IsWrong): Targets {
  return new Map(
    [...targets].map(([cell, values]) => [
      cell,
      values.digit !== 0 && isWrong(cell, values.digit) ? { digit: 0, notes: 0 } : values,
    ]),
  )
}

/** The moves that give the listed cells these values and leave every other cell as it is. */
export function movesTo(board: BoardState, targets: Targets): MoveAction[] {
  const actions: MoveAction[] = []
  let current = board
  const play = (action: MoveAction) => {
    const next = applyAction(current, action)
    if (next === current) return
    current = next
    actions.push(action)
  }

  // Digits first, because entering one also removes notes from its peers.
  for (const [cell, { digit }] of targets) {
    if (digit === digitAt(current.grid, cell)) continue
    play(digit === 0 ? { kind: 'clear', cell } : { kind: 'set', cell, digit })
  }
  for (const cell of CELLS) {
    if (digitAt(current.grid, cell) !== 0) continue
    const wanted = targets.get(cell)?.notes ?? board.notes[cell]
    for (const digit of noteDigits(current.notes[cell] ^ wanted)) {
      play({ kind: 'toggle_note', cell, digit })
    }
  }
  return actions
}

function travel(
  history: History,
  board: BoardState,
  direction: 'undo' | 'redo',
  isWrong: IsWrong,
) {
  const other = direction === 'undo' ? 'redo' : 'undo'
  const side = direction === 'undo' ? 'before' : 'after'
  const stack = [...history[direction]]

  let step: Step | undefined
  while ((step = stack.pop())) {
    const targets: Targets = new Map(step.map((change) => [change.cell, change[side]]))
    const actions = movesTo(board, safeTargets(targets, isWrong))
    if (actions.length === 0) continue
    // Taking away a wrong digit is one way: redoing it would be a second mistake.
    const removesWrong = step.some(({ cell }) => board.wrong_cells.includes(cell))
    const opposite = removesWrong ? history[other] : [...history[other], step]
    return { history: { ...history, [direction]: stack, [other]: opposite }, actions, targets }
  }
  return { history: { ...history, [direction]: stack }, actions: [], targets: null }
}

export const undo = (history: History, board: BoardState, isWrong = nothingKnown) =>
  travel(history, board, 'undo', isWrong)
export const redo = (history: History, board: BoardState, isWrong = nothingKnown) =>
  travel(history, board, 'redo', isWrong)
