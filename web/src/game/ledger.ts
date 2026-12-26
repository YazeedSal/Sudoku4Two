/**
 * Keeps a board that answers at once together with what the server has confirmed. Pure, and
 * knows nothing of how moves travel: solo sends them over REST, a shared board would feed the
 * same functions from a WebSocket.
 *
 * What the player sees is `view`: the confirmed board with the unanswered moves applied on
 * top. Whether a digit is wrong only ever comes from the server.
 */
import { digitAt, isGiven, withDigit } from '../board/cells'
import { applyAction, movesTo, safeTargets, type Targets } from '../board/moves'
import type { BoardState, CellState, MoveAction, MoveId, Seq } from '../contract/rest'

/** A move with its id, the same however often it is sent. */
export interface PendingMove {
  id: MoveId
  action: MoveAction
}

/**
 * An undo or redo is queued as what it wants to bring back, not as moves. It becomes moves
 * only when everything before it has been answered: by then it is known which of those
 * digits are wrong, and those are not entered again.
 */
export type Pending = PendingMove | Restore

/** `since`: see `changedByOthers`. Only a shared board has it. */
export interface Restore {
  targets: Targets
  since?: number
}

export interface Ledger {
  /** The board as the server last told it. */
  readonly confirmed: BoardState
  readonly seq: Seq
  /** Not yet answered, oldest first. */
  readonly pending: readonly Pending[]
  /** Every "cell:digit" the server has ever called wrong. */
  readonly wrong: ReadonlySet<string>
  /** On a shared board: how many changes by others have been seen, */
  readonly others: number
  /** and, by cell, the number of the last of them that touched it. */
  readonly othersAt: ReadonlyMap<number, number>
}

export interface Answer {
  moveId: MoveId
  seq: Seq
  changes: CellState[]
  /** Where the server says it: a check on top of the others. */
  filledCells?: number
}

/**
 * `applied`: the board now includes the move. `old`: it already did. `diverged`: the server's
 * board is not the one expected, so the whole game must be loaded again.
 */
export type Verdict = 'applied' | 'old' | 'diverged'

const key = (cell: number, digit: number) => `${cell}:${digit}`

function learn(wrong: ReadonlySet<string>, found: string[]): ReadonlySet<string> {
  return found.every((item) => wrong.has(item)) ? wrong : new Set([...wrong, ...found])
}

const wrongOnBoard = (board: BoardState) =>
  board.wrong_cells.map((cell) => key(cell, digitAt(board.grid, cell)))

export const createLedger = (board: BoardState, seq: Seq): Ledger => ({
  confirmed: board,
  seq,
  pending: [],
  wrong: new Set(wrongOnBoard(board)),
  others: 0,
  othersAt: new Map(),
})

/** Whether another player has changed this cell after `others` stood at `since`. */
export const changedByOthers = (ledger: Ledger, cell: number, since: number) =>
  (ledger.othersAt.get(cell) ?? 0) > since

function markOthers(ledger: Ledger, cells: readonly number[]): Ledger {
  if (cells.length === 0) return ledger
  const others = ledger.others + 1
  const othersAt = new Map(ledger.othersAt)
  for (const cell of cells) othersAt.set(cell, others)
  return { ...ledger, others, othersAt }
}

export const isKnownWrong = (ledger: Ledger, cell: number, digit: number) =>
  ledger.wrong.has(key(cell, digit))

function movesFor(ledger: Ledger, board: BoardState, { targets, since }: Restore): MoveAction[] {
  // Asked again here: the other player may have moved since the undo was pressed.
  const mine =
    since === undefined
      ? targets
      : new Map([...targets].filter(([cell]) => !changedByOthers(ledger, cell, since)))
  return movesTo(
    board,
    safeTargets(mine, (cell, digit) => isKnownWrong(ledger, cell, digit)),
  )
}

export function view(ledger: Ledger): BoardState {
  return ledger.pending.reduce(
    (board, entry) =>
      'action' in entry
        ? applyAction(board, entry.action)
        : movesFor(ledger, board, entry).reduce(applyAction, board),
    ledger.confirmed,
  )
}

export const push = (ledger: Ledger, entry: Pending): Ledger => ({
  ...ledger,
  pending: [...ledger.pending, entry],
})

/** Turns an undo or redo at the head of the queue into the moves it means now. */
export function expand(ledger: Ledger, newId: () => MoveId): Ledger {
  let next = ledger
  while (next.pending.length > 0 && 'targets' in next.pending[0]) {
    const [head, ...rest] = next.pending
    const moves = movesFor(next, next.confirmed, head as Restore)
    next = { ...next, pending: [...moves.map((action) => ({ id: newId(), action })), ...rest] }
  }
  return next
}

export const drop = (ledger: Ledger, moveId: MoveId): Ledger => ({
  ...ledger,
  pending: ledger.pending.filter((entry) => !('id' in entry) || entry.id !== moveId),
})

export const clearPending = (ledger: Ledger): Ledger => ({ ...ledger, pending: [] })

function withCells(board: BoardState, changes: CellState[]): BoardState {
  let { grid } = board
  const notes = [...board.notes]
  const wrong = new Set(board.wrong_cells)
  for (const change of changes) {
    grid = withDigit(grid, change.cell, change.digit)
    notes[change.cell] = change.notes
    if (change.wrong) wrong.add(change.cell)
    else wrong.delete(change.cell)
  }
  return { ...board, grid, notes, wrong_cells: [...wrong].sort((a, b) => a - b) }
}

const filled = (board: BoardState) =>
  [...board.grid].filter((digit, cell) => digit !== '0' && !isGiven(board, cell)).length

const sameCells = (a: BoardState, b: BoardState) =>
  a.grid === b.grid && a.notes.every((mask, cell) => mask === b.notes[cell])

/**
 * The server accepted a move: one of ours, or on a shared board someone else's, which then
 * matches nothing that is pending. Changes are applied only in order (see "Rules for moves").
 */
export function accept(
  ledger: Ledger,
  answer: Answer,
  byOther = false,
): { ledger: Ledger; verdict: Verdict } {
  const own = ledger.pending.find(
    (entry): entry is PendingMove => 'id' in entry && entry.id === answer.moveId,
  )
  const rest = drop(ledger, answer.moveId)
  if (answer.seq <= ledger.seq) return { ledger: rest, verdict: 'old' }

  const confirmed = withCells(ledger.confirmed, answer.changes)
  const next: Ledger = {
    ...(byOther ? markOthers(rest, answer.changes.map((c) => c.cell)) : rest),
    confirmed,
    seq: answer.seq,
    wrong: learn(
      ledger.wrong,
      answer.changes.filter((c) => c.wrong).map((c) => key(c.cell, c.digit)),
    ),
  }
  const expected =
    answer.seq === ledger.seq + 1 &&
    (answer.filledCells === undefined || filled(confirmed) === answer.filledCells) &&
    (!own || sameCells(applyAction(ledger.confirmed, own.action), confirmed))
  return { ledger: next, verdict: expected ? 'applied' : 'diverged' }
}

/** The server's board replaces the confirmed one. Unanswered moves stay. */
export const adopt = (ledger: Ledger, board: BoardState, seq: Seq): Ledger => ({
  ...ledger,
  confirmed: board,
  seq,
  wrong: learn(ledger.wrong, wrongOnBoard(board)),
})

/**
 * `adopt` on a shared board. Cells that are neither as before nor as our own unanswered moves
 * would make them were changed by the other player, as were those in `theirs`.
 */
export function adoptShared(
  ledger: Ledger,
  board: BoardState,
  seq: Seq,
  theirs: readonly number[] = [],
): Ledger {
  const before = ledger.confirmed
  const expected = view(ledger)
  const differs = (other: BoardState, cell: number) =>
    board.grid[cell] !== other.grid[cell] || board.notes[cell] !== other.notes[cell]
  const changed = board.notes.flatMap((_, cell) =>
    theirs.includes(cell) || (differs(before, cell) && differs(expected, cell)) ? [cell] : [],
  )
  return adopt(markOthers(ledger, changed), board, seq)
}
