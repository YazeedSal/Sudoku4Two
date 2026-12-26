/**
 * Keeps one player's tournament in step with the server: the current puzzle, moves and skips,
 * one request at a time. The same line and ledger as solo (game/line.ts, game/ledger.ts).
 * Every move names its puzzle, and a new puzzle starts a new board. No React here.
 */
import { api, ApiError } from '../api/client'
import type { Targets } from '../board/moves'
import type {
  BoardState,
  Difficulty,
  Id,
  MoveAction,
  MoveId,
  TournamentMoveResponse,
  TournamentPlay,
  TournamentStatus,
} from '../contract/rest'
import * as ledgers from '../game/ledger'
import { createLine, newMoveId, type Connection, type Halt, type Task } from '../game/line'
import { MAX_PENDING } from '../game/sync'
import { serverNow, timed } from './serverClock'

export interface PlayTransport {
  get(): Promise<TournamentPlay>
  move(number: number, id: MoveId, action: MoveAction): Promise<TournamentMoveResponse>
  skip(number: number): Promise<TournamentPlay>
}

export const playTransport = (tournamentId: Id): PlayTransport => {
  const params = { tournament_id: tournamentId }
  const time = (play: TournamentPlay) => play.server_time
  return {
    get: () => timed(() => api('getTournamentPlay', { params }), time),
    move: (puzzle_number, move_id, action) =>
      timed(
        () => api('submitTournamentMove', { params, body: { move_id, puzzle_number, action } }),
        (answer) => answer.play.server_time,
      ),
    skip: (puzzle_number) =>
      timed(() => api('skipTournamentPuzzle', { params, body: { puzzle_number } }), time),
  }
}

export interface PlaySnapshot {
  status: TournamentStatus
  /** In the server's time, milliseconds. */
  startsAt: number
  endsAt: number
  /** The current puzzle. Null before the first one has been seen. */
  number: number | null
  difficulty: Difficulty | null
  /** What the player sees: ahead of the server by the unanswered moves. */
  board: BoardState | null
  solved: number
  allSolved: boolean
  lockedUntil: number | null
  /** Null: a puzzle may be skipped now. */
  skipAt: number | null
  /** A skip is on its way. */
  skipping: boolean
  pending: number
  full: boolean
  connection: Connection
  halted: Halt | null
  reviewNotice: string | null
  /** Moves the server refused because the time was up. */
  late: number
  /** Moves were dropped because the player is on another puzzle than this page thought. */
  moved: boolean
}

type Job = 'get' | 'skip' | 'move'

export function createPlaySync(
  first: TournamentPlay,
  transport: PlayTransport = playTransport(first.tournament_id),
  newId: () => MoveId = newMoveId,
) {
  let ledger: ledgers.Ledger | null = null
  let number: number | null = null
  let difficulty: Difficulty | null = null
  let status = first.status
  let startsAt = 0
  let endsAt = 0
  let solved = 0
  let allSolved = false
  let lockedUntil: number | null = null
  let skipAt: number | null = null
  let reviewNotice: string | null = null
  let skipRequest: number | null = null
  let needsReload = false
  let wantSync = false
  let late = 0
  let moved = false
  const listeners = new Set<() => void>()

  const line = createLine({
    next: nextTask,
    changed: () => changed(),
    resumed() {
      wantSync = true
      changed()
    },
  })

  function takePlay(play: TournamentPlay) {
    status = play.status
    startsAt = Date.parse(play.starts_at)
    endsAt = Date.parse(play.ends_at)
    solved = play.solved_count
    allSolved = play.all_solved
    lockedUntil = play.locked_until === null ? null : Date.parse(play.locked_until)
    skipAt = play.skip_available_at === null ? null : Date.parse(play.skip_available_at)
    reviewNotice = play.review_notice
    const puzzle = play.puzzle
    if (puzzle) {
      if (puzzle.number !== number || !ledger) {
        // Whatever still waited was meant for the puzzle before.
        ledger = ledgers.createLedger(puzzle.board, puzzle.seq)
        number = puzzle.number
        difficulty = puzzle.difficulty
        skipRequest = null
      } else if (puzzle.seq >= ledger.seq) {
        ledger = ledgers.adopt(ledger, puzzle.board, puzzle.seq)
      }
    } else if (allSolved && ledger) {
      ledger = ledgers.clearPending(ledger)
    }
  }
  takePlay(first)

  function takeAnswer(answer: TournamentMoveResponse) {
    if (ledger && answer.puzzle_number === number) {
      const { ledger: next, verdict } = ledgers.accept(ledger, {
        moveId: answer.move_id,
        seq: answer.seq,
        changes: answer.changes,
      })
      ledger = next
      // The reply carries the whole board while there is one to play.
      if (verdict === 'diverged' && !answer.play.puzzle) needsReload = true
      moved = false
    }
    takePlay(answer.play)
  }

  function makeSnapshot(): PlaySnapshot {
    return {
      status,
      startsAt,
      endsAt,
      number,
      difficulty,
      board: ledger ? ledgers.view(ledger) : null,
      solved,
      allSolved,
      lockedUntil,
      skipAt,
      skipping: skipRequest !== null,
      pending: ledger?.pending.length ?? 0,
      full: (ledger?.pending.length ?? 0) >= MAX_PENDING,
      connection: line.connection(),
      halted: line.halted(),
      reviewNotice,
      late,
      moved,
    }
  }
  let snapshot = makeSnapshot()

  function changed() {
    snapshot = makeSnapshot()
    listeners.forEach((listener) => listener())
  }

  const locked = () => lockedUntil !== null && lockedUntil > serverNow()

  function nextJob(): Job | null {
    if (needsReload || wantSync) return 'get'
    if (ledger) ledger = ledgers.expand(ledger, newId)
    const sends = skipRequest !== null ? 'skip' : ledger?.pending.length ? 'move' : null
    if (!sends) return null
    // Frozen: what waits is sent when the freeze is over, unless the end comes first.
    if (locked() && lockedUntil! < endsAt) {
      line.sleep(lockedUntil! - serverNow() + 50)
      return null
    }
    return sends
  }

  function failed(error: unknown, job: Job, moveId: MoveId | null) {
    const code = error instanceof ApiError ? error.code : 'invalid_response'
    switch (code) {
      case 'unauthorized':
        return line.halt('signed-out')
      case 'not_found':
        return line.halt('not-found')
      case 'forbidden':
        return line.halt('refused')
      case 'tournament_not_running':
        if (job === 'get') break
        if (job === 'move' && ledger) {
          late += ledger.pending.length
          ledger = ledgers.clearPending(ledger)
        }
        skipRequest = null
        needsReload = true
        return
      case 'penalty':
        // The reload says until when. A short pause keeps this from spinning.
        needsReload = true
        return line.sleep(500)
      case 'wrong_puzzle':
        if (ledger) ledger = ledgers.clearPending(ledger)
        skipRequest = null
        needsReload = true
        moved = true
        return
      case 'skip_not_ready':
        skipRequest = null
        needsReload = true
        return
      case 'given_cell':
      case 'cell_filled':
      case 'move_id_reused':
      case 'validation_error':
        // Never accepted, however often it is sent.
        if (job === 'move' && moveId && ledger) {
          ledger = ledgers.drop(ledger, moveId)
          needsReload = true
          return
        }
        if (job === 'skip') {
          skipRequest = null
          needsReload = true
          return
        }
    }
    line.retry(error)
  }

  function nextTask(): Task | null {
    const job = nextJob()
    // An undo can turn out to need no move at all.
    if ((ledger?.pending.length ?? 0) !== snapshot.pending) changed()
    if (!job) return null
    const head = job === 'move' ? (ledger!.pending[0] as ledgers.PendingMove) : null
    const puzzle = job === 'skip' ? skipRequest! : number!
    return {
      async run() {
        if (head) {
          const answer = await transport.move(puzzle, head.id, head.action)
          return () => takeAnswer(answer)
        }
        const play = await (job === 'skip' ? transport.skip(puzzle) : transport.get())
        return () => {
          if (job === 'get') {
            needsReload = false
            wantSync = false
          } else {
            skipRequest = null
          }
          takePlay(play)
        }
      },
      failed: (error) => failed(error, job, head?.id ?? null),
    }
  }

  /** Whether the player may do something to the puzzle now. */
  const playable = (puzzle: number) =>
    !line.disposed() &&
    !line.halted() &&
    puzzle === number &&
    skipRequest === null &&
    !allSolved &&
    status === 'running' &&
    serverNow() < endsAt &&
    !locked()

  function queue(puzzle: number, entry: ledgers.Pending): boolean {
    if (!ledger || !playable(puzzle) || ledger.pending.length >= MAX_PENDING) return false
    ledger = ledgers.push(ledger, entry)
    moved = false
    changed()
    void line.pump()
    return true
  }

  return {
    tournamentId: first.tournament_id,
    gameId: `tournament:${first.tournament_id}`,
    get: () => snapshot,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    /** `puzzle` is the one on screen: false if it is not the current one, or nothing goes. */
    move: (puzzle: number, action: MoveAction) => queue(puzzle, { id: newId(), action }),
    restore: (puzzle: number, targets: Targets) => queue(puzzle, { targets }),
    isWrong: (cell: number, digit: number) =>
      ledger !== null && ledgers.isKnownWrong(ledger, cell, digit),
    skip(puzzle: number): boolean {
      if (!ledger || !playable(puzzle) || (skipAt !== null && skipAt > serverNow())) return false
      // Unsent moves of a puzzle that is given up do not matter any more.
      ledger = ledgers.clearPending(ledger)
      skipRequest = puzzle
      changed()
      line.retryNow()
      return true
    },
    /** Asks again, now. */
    refresh() {
      wantSync = true
      line.retryNow()
    },
    retryNow: line.retryNow,
    dispose() {
      line.dispose()
      listeners.clear()
    },
  }
}

export type PlaySync = ReturnType<typeof createPlaySync>
