/**
 * A downloaded level played on the device. It answers the calls a solo game makes of the
 * server, from what is stored, so that the page and `createSoloSync` work as they do online.
 * The rules are the ones of contract/README.md; the server judges only the finished grid.
 */
import { ApiError } from '../api/client'
import { digitAt, isGiven } from '../board/cells'
import { applyAction } from '../board/moves'
import type {
  BoardState,
  CellState,
  Id,
  MoveAction,
  MoveId,
  SoloGame,
  SoloMoveResponse,
} from '../contract/rest'
import { IDLE_CAP_MS, type Transport } from '../game/sync'
import { solve } from './solver'
import { updateLevel, type Attempt, type Owner, type SavedLevel } from './store'

export const MISTAKE_LIMIT = 3

/** A version 4 UUID. `crypto.randomUUID` is missing on pages without HTTPS. */
export function uuid(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})/, '$1-$2-$3-$4-')
}

const gone = () => new ApiError('not_found', 'This level is not on the device.', 404)
const notActive = () => new ApiError('game_not_active', 'This game is over.', 409)

function newAttempt(puzzle: string, showMistakes: boolean): Attempt {
  const solution = solve(puzzle)
  if (!solution) throw new Error('This puzzle has no solution.')
  return {
    id: uuid(),
    showMistakes,
    solution,
    grid: puzzle,
    notes: Array<number>(81).fill(0),
    seq: 0,
    mistakes: 0,
    status: 'active',
    elapsedMs: 0,
    clockAt: Date.now(),
    startedAt: Date.now(),
  }
}

/** The game being played on a level, started now if there is none. */
export function beginAttempt(userId: Id, levelId: Id, showMistakes: boolean) {
  return updateLevel(userId, levelId, (level) => {
    level.attempt ??= newAttempt(level.puzzle, showMistakes)
  })
}

export function restartAttempt(userId: Id, levelId: Id, showMistakes: boolean) {
  return updateLevel(userId, levelId, (level) => {
    level.attempt = newAttempt(level.puzzle, showMistakes)
  })
}

function count(attempt: Attempt) {
  if (attempt.clockAt === null) return
  const now = Date.now()
  attempt.elapsedMs += Math.min(Math.max(0, now - attempt.clockAt), IDLE_CAP_MS)
  attempt.clockAt = now
}

function board(puzzle: string, attempt: Attempt): BoardState {
  const state = { puzzle, grid: attempt.grid, notes: attempt.notes, wrong_cells: [] as number[] }
  if (attempt.showMistakes) {
    state.wrong_cells = [...attempt.grid].flatMap((digit, cell) =>
      digit !== '0' && !isGiven(state, cell) && digit !== attempt.solution[cell] ? [cell] : [],
    )
  }
  return state
}

const filled = (puzzle: string, grid: string) =>
  [...grid].filter((digit, cell) => digit !== '0' && puzzle[cell] === '0').length

function result(puzzle: string, attempt: Attempt): SoloGame['result'] {
  if (attempt.status === 'active') return null
  return {
    player_id: 'p1',
    outcome: attempt.status === 'finished' ? 'solved' : 'failed',
    filled_cells: filled(puzzle, attempt.grid),
    mistakes: attempt.showMistakes ? attempt.mistakes : null,
    duration_ms: attempt.status === 'finished' ? attempt.elapsedMs : null,
  }
}

/** The stored game in the shape the server gives a solo game. */
export function viewOf(level: SavedLevel): SoloGame {
  const attempt = level.attempt!
  return {
    game_id: `offline-${attempt.id}`,
    level_id: level.levelId,
    difficulty: level.difficulty,
    status: attempt.status,
    paused: attempt.status === 'active' && attempt.clockAt === null,
    seq: attempt.seq,
    board: board(level.puzzle, attempt),
    show_mistakes: attempt.showMistakes,
    mistake_limit: attempt.showMistakes ? MISTAKE_LIMIT : null,
    mistakes: attempt.showMistakes ? attempt.mistakes : null,
    filled_cells: filled(level.puzzle, attempt.grid),
    elapsed_ms: attempt.elapsedMs,
    hints_used: 0,
    started_at: new Date(attempt.startedAt).toISOString(),
    result: result(level.puzzle, attempt),
    xp: level.solved?.resultId === attempt.id ? level.solved.xp : null,
  }
}

export function localTransport(owner: Owner, levelId: Id, attemptId: string): Transport {
  const userId = owner.user_id

  /** The stored game, changed by `change`. Gone if the level was removed or restarted. */
  async function onAttempt(change: (attempt: Attempt, level: SavedLevel) => void) {
    const level = await updateLevel(userId, levelId, (saved) => {
      if (saved.attempt?.id === attemptId) change(saved.attempt, saved)
    })
    if (level?.attempt?.id !== attemptId) throw gone()
    return level
  }

  async function move(move_id: MoveId, action: MoveAction): Promise<SoloMoveResponse> {
    let changes: CellState[] = []
    let refused = false
    const level = await updateLevel(userId, levelId, (saved) => {
      const attempt = saved.attempt
      if (attempt?.id !== attemptId) return
      if (attempt.status !== 'active') {
        refused = true
        return
      }
      const before = { ...board(saved.puzzle, attempt), wrong_cells: [] }
      const after = applyAction(before, action)
      const changed = after.notes.flatMap((mask, cell) =>
        mask !== before.notes[cell] || after.grid[cell] !== before.grid[cell] ? [cell] : [],
      )
      count(attempt)
      attempt.grid = after.grid
      attempt.notes = after.notes
      attempt.seq += 1
      const wrong = (cell: number) =>
        !isGiven(after, cell) &&
        after.grid[cell] !== '0' &&
        after.grid[cell] !== attempt.solution[cell]
      if (action.kind === 'set' && changed.includes(action.cell) && wrong(action.cell)) {
        attempt.mistakes += 1
      }
      changes = changed.map((cell) => ({
        cell,
        digit: digitAt(after.grid, cell),
        notes: after.notes[cell],
        wrong: attempt.showMistakes && wrong(cell),
      }))
      if (attempt.showMistakes && attempt.mistakes >= MISTAKE_LIMIT) attempt.status = 'failed'
      else if (attempt.grid === attempt.solution) attempt.status = 'finished'
      if (attempt.status === 'active') return
      attempt.clockAt = null
      if (attempt.status !== 'finished') return
      // Kept in the same transaction as the move that solved it: it cannot get lost.
      saved.solved = { resultId: attempt.id, xp: null }
      return {
        resultId: attempt.id,
        userId,
        owner,
        ticket: saved.ticket,
        levelId,
        difficulty: saved.difficulty,
        number: saved.number,
        grid: attempt.grid,
        solvedAt: Date.now(),
        refused: null,
      }
    })
    if (refused) throw notActive()
    if (level?.attempt?.id !== attemptId) throw gone()
    const game = viewOf(level)
    return {
      move_id,
      seq: game.seq,
      changes,
      mistakes: game.mistakes,
      filled_cells: game.filled_cells,
      status: game.status,
      elapsed_ms: game.elapsed_ms,
      result: game.result,
      xp: game.xp,
    }
  }

  async function setPaused(paused: boolean) {
    let refused = false
    const level = await onAttempt((attempt) => {
      if (attempt.status !== 'active') {
        refused = true
        return
      }
      count(attempt)
      if (paused) attempt.clockAt = null
      else attempt.clockAt ??= Date.now()
    })
    if (refused) throw notActive()
    return viewOf(level)
  }

  return {
    move,
    async get() {
      return viewOf(await onAttempt((attempt) => count(attempt)))
    },
    pause: () => setPaused(true),
    resume: () => setPaused(false),
    async hint() {
      throw new ApiError('hints_off', 'There are no hints offline.', 409)
    },
  }
}

