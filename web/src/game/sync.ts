/**
 * Keeps one solo game in step with the server. Everything that changes it goes through one
 * line, one request at a time and in order: moves, pause, resume and reloads. A request
 * that gets no answer is sent again with the same move id, so nothing is lost or doubled.
 *
 * No React here: see useSoloSync.ts.
 */
import { api, ApiError } from '../api/client'
import type { Targets } from '../board/moves'
import type {
  BoardState,
  DurationMs,
  MoveAction,
  MoveId,
  PlayerResult,
  SoloGame,
  SoloHint,
  SoloMoveResponse,
  SoloStatus,
  XpGain,
} from '../contract/rest'
import * as ledgers from './ledger'
import { createLine, newMoveId, type Connection, type Halt, type Task } from './line'

export { RETRY_MS, SLOW_AFTER_MS, type Connection, type Halt } from './line'

export interface Transport {
  move(id: MoveId, action: MoveAction): Promise<SoloMoveResponse>
  get(): Promise<SoloGame>
  pause(): Promise<SoloGame>
  resume(): Promise<SoloGame>
  hint(): Promise<SoloHint>
}

export const restTransport = (gameId: string): Transport => {
  const params = { game_id: gameId }
  return {
    move: (move_id, action) => api('submitMove', { params, body: { move_id, action } }),
    get: () => api('getGame', { params }),
    pause: () => api('pauseGame', { params }),
    resume: () => api('resumeGame', { params }),
    hint: () => api('getHint', { params }),
  }
}

/** More unsent steps than this are refused: the player has to wait for the connection. */
export const MAX_PENDING = 200
/** The server counts at most this long between two requests, so the screen does too. */
export const IDLE_CAP_MS = 5 * 60_000

/** The server's time and when it said so, from which the screen counts on. */
export interface Timer {
  elapsedMs: DurationMs
  at: number
  running: boolean
}

export const timeOn = (timer: Timer, now: number) =>
  timer.elapsedMs + (timer.running ? Math.min(Math.max(0, now - timer.at), IDLE_CAP_MS) : 0)

export interface Snapshot {
  /** What the player sees: ahead of the server by the unanswered moves. */
  board: BoardState
  status: SoloStatus
  /** Null while the game hides mistakes. */
  mistakes: number | null
  result: PlayerResult | null
  /** What a solved game earned, else null. */
  xp: XpGain | null
  /** What the player wants; the server is told as soon as it can be. */
  paused: boolean
  timer: Timer
  pending: number
  full: boolean
  connection: Connection
  halted: Halt | null
  /** The hint for the digits on the board, else null: it goes as soon as they change. */
  hint: SoloHint | null
  /** A hint has been asked for and has not arrived. */
  hintPending: boolean
  /** Why the last hint asked for could not be had. */
  hintError: unknown
  hintsUsed: number
}

type Job = 'move' | 'pause' | 'resume' | 'get' | 'hint'

/** Failures after which asking for the same hint again is worth it. */
const HINT_RETRY = new Set(['network_error', 'invalid_response', 'service_unavailable'])

export function createSoloSync(
  game: SoloGame,
  transport: Transport = restTransport(game.game_id),
  newId: () => MoveId = newMoveId,
) {
  let ledger = ledgers.createLedger(game.board, game.seq)
  let status = game.status
  let mistakes = game.mistakes
  let result = game.result
  let xp = game.xp
  let serverPaused = game.paused
  let paused = game.paused
  /** Goes up when the player pauses or resumes: older replies do not overrule that. */
  let intent = 0
  let timer: Timer = {
    elapsedMs: game.elapsed_ms,
    at: Date.now(),
    running: game.status === 'active' && !game.paused,
  }
  let needsReload = false
  let wantSync = false
  let hintsUsed = game.hints_used
  let hint: SoloHint | null = null
  let hintError: unknown = null
  /**
   * Set while a hint is wanted. `grid` is what it was asked about, so that a digit entered
   * meanwhile cancels it; null if any board will do.
   */
  let wanted: { grid: string | null } | null = null
  const line = createLine({
    next: nextTask,
    changed: () => changed(),
    resumed() {
      wantSync = true
      setTime(timer.elapsedMs)
      changed()
    },
  })
  const listeners = new Set<() => void>()

  function makeSnapshot(): Snapshot {
    const board = ledgers.view(ledger)
    if (hint && hint.grid !== board.grid) hint = null
    if (wanted?.grid != null && wanted.grid !== board.grid) wanted = null
    return {
      board,
      status,
      mistakes,
      result,
      xp,
      paused: status === 'active' && paused,
      timer,
      pending: ledger.pending.length,
      full: ledger.pending.length >= MAX_PENDING,
      connection: line.connection(),
      halted: line.halted(),
      hint,
      hintPending: wanted !== null,
      hintError,
      hintsUsed,
    }
  }
  let snapshot = makeSnapshot()

  function changed() {
    snapshot = makeSnapshot()
    listeners.forEach((listener) => listener())
  }

  /** Takes the server's time, and decides whether the screen counts on from it. */
  function setTime(elapsedMs: number) {
    timer = {
      elapsedMs: result?.duration_ms ?? elapsedMs,
      at: Date.now(),
      running: status === 'active' && !paused && !line.halted(),
    }
  }

  function dropHint() {
    wanted = null
    hint = null
    hintError = null
  }

  function end() {
    ledger = ledgers.clearPending(ledger)
    paused = false
    dropHint()
  }

  function takeGame(next: SoloGame, asked: number) {
    ledger = ledgers.adopt(ledger, next.board, next.seq)
    status = next.status
    mistakes = next.mistakes
    result = next.result
    xp = next.xp
    hintsUsed = next.hints_used
    serverPaused = next.paused
    // Paused from elsewhere, unless the player has said otherwise since this was asked.
    if (next.paused && asked === intent) paused = true
    if (status !== 'active') end()
    setTime(next.elapsed_ms)
  }

  function takeAnswer(answer: SoloMoveResponse) {
    const accepted = ledgers.accept(ledger, {
      moveId: answer.move_id,
      seq: answer.seq,
      changes: answer.changes,
      filledCells: answer.filled_cells,
    })
    ledger = accepted.ledger
    if (accepted.verdict === 'diverged') needsReload = true
    // Counters are those of now, also in the answer to a resend.
    status = answer.status
    mistakes = answer.mistakes
    result = answer.result
    xp = answer.xp
    if (status !== 'active') {
      // The final board is the server's: load it, so that it is exactly right.
      needsReload = true
      end()
    }
    setTime(answer.elapsed_ms)
  }

  function takeHint(answer: SoloHint) {
    hintsUsed = answer.hints_used
    if (!wanted) return
    if (answer.seq !== ledger.seq) {
      // The game was changed elsewhere: load it, then ask about what it is now.
      needsReload = true
      wanted = { grid: null }
      return
    }
    hint = answer
    wanted = null
  }

  function nextJob(): Job | null {
    if (needsReload) return 'get'
    if (status === 'active') {
      if (serverPaused && !paused) return 'resume'
      if (!serverPaused) {
        ledger = ledgers.expand(ledger, newId)
        if (ledger.pending.length > 0) return 'move'
        if (wanted && !paused) return 'hint'
        if (paused) return 'pause'
      }
    }
    return wantSync ? 'get' : null
  }

  function failed(error: unknown, job: Job, moveId: MoveId | null) {
    const code = error instanceof ApiError ? error.code : 'invalid_response'
    if (job === 'hint') {
      // Never retried into a refusal, which would hold up the moves behind it.
      const elsewhere = ['unauthorized', 'not_found', 'forbidden', 'game_paused', 'game_not_active']
      if (!elsewhere.includes(code)) {
        if (HINT_RETRY.has(code)) line.retry(error)
        else {
          wanted = null
          hintError = error
        }
        return
      }
      wanted = null
    }
    switch (code) {
      case 'unauthorized':
        return halt('signed-out')
      case 'not_found':
        return halt('not-found')
      case 'forbidden':
        return halt('refused')
      case 'game_paused':
        serverPaused = true
        paused = true
        setTime(timeOn(timer, Date.now()))
        return
      case 'game_not_active':
        ledger = ledgers.clearPending(ledger)
        needsReload = true
        return
      case 'given_cell':
      case 'cell_filled':
      case 'move_id_reused':
      case 'validation_error':
        // This move will never be accepted. The board is not what it was thought to be.
        if (job === 'move' && moveId) {
          ledger = ledgers.drop(ledger, moveId)
          needsReload = true
          return
        }
    }
    line.retry(error)
  }

  function halt(why: Halt) {
    line.halt(why)
    timer = { elapsedMs: timeOn(timer, Date.now()), at: Date.now(), running: false }
  }

  function nextTask(): Task | null {
    const job = nextJob()
    // An undo can turn out to need no move at all.
    if (ledger.pending.length !== snapshot.pending) changed()
    if (!job) return null
    const head = job === 'move' ? (ledger.pending[0] as ledgers.PendingMove) : null
    const asked = intent
    return {
      async run() {
        if (head) {
          const answer = await transport.move(head.id, head.action)
          return () => takeAnswer(answer)
        }
        if (job === 'hint') {
          const answer = await transport.hint()
          return () => takeHint(answer)
        }
        const next = await transport[job as 'get' | 'pause' | 'resume']()
        return () => {
          if (job === 'get') {
            needsReload = false
            wantSync = false
          }
          takeGame(next, asked)
        }
      },
      failed: (error) => failed(error, job, head?.id ?? null),
    }
  }

  function queue(entry: ledgers.Pending): boolean {
    if (line.disposed() || line.halted() || status !== 'active' || paused) return false
    if (ledger.pending.length >= MAX_PENDING) return false
    ledger = ledgers.push(ledger, entry)
    changed()
    void line.pump()
    return true
  }

  return {
    gameId: game.game_id,
    get: () => snapshot,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    /** False if the move cannot be taken: paused, over, or too many are waiting. */
    move: (action: MoveAction) => queue({ id: newId(), action }),
    restore: (targets: Targets) => queue({ targets }),
    isWrong: (cell: number, digit: number) => ledgers.isKnownWrong(ledger, cell, digit),
    setPaused(next: boolean) {
      if (line.disposed() || status !== 'active' || next === paused) return
      const running = !next && !line.halted()
      timer = { elapsedMs: timeOn(timer, Date.now()), at: Date.now(), running }
      paused = next
      if (next) wanted = null
      intent += 1
      changed()
      void line.pump()
    },
    /** Asks for the next step. The moves already made are sent first. */
    requestHint() {
      if (line.disposed() || line.halted() || status !== 'active' || paused) return
      if (!game.show_mistakes || wanted || hint) return
      hintError = null
      wanted = { grid: ledgers.view(ledger).grid }
      changed()
      void line.pump()
    },
    dismissHint() {
      dropHint()
      changed()
    },
    /** Asks for the game again: it keeps the time counting and finds changes made elsewhere. */
    refresh() {
      wantSync = true
      void line.pump()
    },
    retryNow: line.retryNow,
    dispose() {
      line.dispose()
      listeners.clear()
    },
  }
}

export type SoloSync = ReturnType<typeof createSoloSync>
