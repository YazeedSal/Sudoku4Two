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
  SoloMoveResponse,
  SoloStatus,
  XpGain,
} from '../contract/rest'
import * as ledgers from './ledger'

export interface Transport {
  move(id: MoveId, action: MoveAction): Promise<SoloMoveResponse>
  get(): Promise<SoloGame>
  pause(): Promise<SoloGame>
  resume(): Promise<SoloGame>
}

export const restTransport = (gameId: string): Transport => {
  const params = { game_id: gameId }
  return {
    move: (move_id, action) => api('submitMove', { params, body: { move_id, action } }),
    get: () => api('getGame', { params }),
    pause: () => api('pauseGame', { params }),
    resume: () => api('resumeGame', { params }),
  }
}

/** More unsent steps than this are refused: the player has to wait for the connection. */
export const MAX_PENDING = 200
/** A request unanswered for this long is mentioned. */
export const SLOW_AFTER_MS = 4_000
/** Waits between tries; the last one repeats. */
export const RETRY_MS = [1_000, 2_000, 4_000, 8_000, 15_000]
/** The server counts at most this long between two requests, so the screen does too. */
export const IDLE_CAP_MS = 5 * 60_000

export type Connection = 'ok' | 'slow' | 'retrying'
/** Why nothing is being sent any more, until `retryNow`. */
export type Halt = 'signed-out' | 'not-found' | 'refused'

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
}

export const uuid = () =>
  typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID()
    : // Pages served without HTTPS have no randomUUID.
      Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) =>
        b.toString(16).padStart(2, '0'),
      ).join('')

type Job = 'move' | 'pause' | 'resume' | 'get'

export function createSoloSync(
  game: SoloGame,
  transport: Transport = restTransport(game.game_id),
  newId: () => MoveId = uuid,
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
  let connection: Connection = 'ok'
  let halted: Halt | null = null

  let busy = false
  let disposed = false
  let needsReload = false
  let wantSync = false
  let tries = 0
  let waiting: ReturnType<typeof setTimeout> | undefined
  const listeners = new Set<() => void>()

  function makeSnapshot(): Snapshot {
    return {
      board: ledgers.view(ledger),
      status,
      mistakes,
      result,
      xp,
      paused: status === 'active' && paused,
      timer,
      pending: ledger.pending.length,
      full: ledger.pending.length >= MAX_PENDING,
      connection,
      halted,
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
      running: status === 'active' && !paused && !halted,
    }
  }

  function end() {
    ledger = ledgers.clearPending(ledger)
    paused = false
  }

  function takeGame(next: SoloGame, asked: number) {
    ledger = ledgers.adopt(ledger, next.board, next.seq)
    status = next.status
    mistakes = next.mistakes
    result = next.result
    xp = next.xp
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

  function nextJob(): Job | null {
    if (needsReload) return 'get'
    if (status === 'active') {
      if (serverPaused && !paused) return 'resume'
      if (!serverPaused) {
        ledger = ledgers.expand(ledger, newId)
        if (ledger.pending.length > 0) return 'move'
        if (paused) return 'pause'
      }
    }
    return wantSync ? 'get' : null
  }

  function failed(error: unknown, job: Job, moveId: MoveId | null) {
    const code = error instanceof ApiError ? error.code : 'invalid_response'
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
    connection = 'retrying'
    const after = error instanceof ApiError ? error.retryAfter : null
    const delay = after !== null ? after * 1000 : RETRY_MS[Math.min(tries, RETRY_MS.length - 1)]
    tries += 1
    waiting = setTimeout(() => {
      waiting = undefined
      void pump()
    }, delay)
  }

  function halt(why: Halt) {
    halted = why
    timer = { elapsedMs: timeOn(timer, Date.now()), at: Date.now(), running: false }
  }

  async function pump() {
    if (busy || disposed || halted || waiting !== undefined) return
    const job = nextJob()
    // An undo can turn out to need no move at all.
    if (ledger.pending.length !== snapshot.pending) changed()
    if (disposed || !job) return
    busy = true
    const head = job === 'move' ? (ledger.pending[0] as ledgers.PendingMove) : null
    const asked = intent
    const slow = setTimeout(() => {
      if (connection === 'ok') {
        connection = 'slow'
        changed()
      }
    }, SLOW_AFTER_MS)
    try {
      if (head) {
        const answer = await transport.move(head.id, head.action)
        if (disposed) return
        takeAnswer(answer)
      } else {
        const next = await transport[job as 'get' | 'pause' | 'resume']()
        if (disposed) return
        if (job === 'get') {
          needsReload = false
          wantSync = false
        }
        takeGame(next, asked)
      }
      connection = 'ok'
      tries = 0
    } catch (error) {
      if (disposed) return
      failed(error, job, head?.id ?? null)
    } finally {
      clearTimeout(slow)
      busy = false
    }
    changed()
    void pump()
  }

  function queue(entry: ledgers.Pending): boolean {
    if (disposed || halted || status !== 'active' || paused) return false
    if (ledger.pending.length >= MAX_PENDING) return false
    ledger = ledgers.push(ledger, entry)
    changed()
    void pump()
    return true
  }

  function retryNow() {
    if (disposed) return
    clearTimeout(waiting)
    waiting = undefined
    if (halted) {
      halted = null
      wantSync = true
      setTime(timer.elapsedMs)
      changed()
    }
    void pump()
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
      if (disposed || status !== 'active' || next === paused) return
      timer = { elapsedMs: timeOn(timer, Date.now()), at: Date.now(), running: !next && !halted }
      paused = next
      intent += 1
      changed()
      void pump()
    },
    /** Asks for the game again: it keeps the time counting and finds changes made elsewhere. */
    refresh() {
      wantSync = true
      void pump()
    },
    retryNow,
    dispose() {
      disposed = true
      clearTimeout(waiting)
      listeners.clear()
    },
  }
}

export type SoloSync = ReturnType<typeof createSoloSync>
