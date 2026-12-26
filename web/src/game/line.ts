/**
 * One request at a time, in order. A request without an answer is tried again after a
 * growing wait. Shared by the games that send moves: it knows nothing about them.
 */
import { ApiError } from '../api/client'

/** A request unanswered for this long is mentioned. */
export const SLOW_AFTER_MS = 4_000
/** Waits between tries; the last one repeats. */
export const RETRY_MS = [1_000, 2_000, 4_000, 8_000, 15_000]

export type Connection = 'ok' | 'slow' | 'retrying'
/** Why nothing is being sent any more, until `retryNow`. */
export type Halt = 'signed-out' | 'not-found' | 'refused'

export interface Task {
  /** Sends the request, and returns what to do with the answer. */
  run(): Promise<() => void>
  /** The request failed: decide what to change, and call `retry` if it is worth it. */
  failed(error: unknown): void
}

export function createLine(options: {
  /** The next request, or null if there is nothing to do. */
  next(): Task | null
  changed(): void
  /** `retryNow` was called while halted. */
  resumed(): void
}) {
  let connection: Connection = 'ok'
  let halted: Halt | null = null
  let busy = false
  let disposed = false
  let tries = 0
  let waiting: ReturnType<typeof setTimeout> | undefined

  function wait(ms: number) {
    waiting = setTimeout(() => {
      waiting = undefined
      void pump()
    }, ms)
  }

  async function pump() {
    if (busy || disposed || halted || waiting !== undefined) return
    const task = options.next()
    if (disposed || !task) return
    busy = true
    const slow = setTimeout(() => {
      if (connection === 'ok') {
        connection = 'slow'
        options.changed()
      }
    }, SLOW_AFTER_MS)
    try {
      const apply = await task.run()
      if (disposed) return
      apply()
      connection = 'ok'
      tries = 0
    } catch (error) {
      if (disposed) return
      task.failed(error)
    } finally {
      clearTimeout(slow)
      busy = false
    }
    options.changed()
    void pump()
  }

  return {
    pump,
    connection: () => connection,
    halted: () => halted,
    disposed: () => disposed,
    /** Tries the same again later, as long as the server asked or a bit longer each time. */
    retry(error: unknown) {
      connection = 'retrying'
      const after = error instanceof ApiError ? error.retryAfter : null
      const delay = after !== null ? after * 1000 : RETRY_MS[Math.min(tries, RETRY_MS.length - 1)]
      tries += 1
      wait(delay)
    },
    /** Sends nothing for this long. Not a failure. `retryNow` ends it early. */
    sleep(ms: number) {
      clearTimeout(waiting)
      wait(ms)
    },
    halt(why: Halt) {
      halted = why
    },
    retryNow() {
      if (disposed) return
      clearTimeout(waiting)
      waiting = undefined
      if (halted) {
        halted = null
        options.resumed()
      }
      void pump()
    },
    dispose() {
      disposed = true
      clearTimeout(waiting)
    },
  }
}

export const newMoveId = (): string =>
  typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID()
    : // Pages served without HTTPS have no randomUUID.
      Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) =>
        b.toString(16).padStart(2, '0'),
      ).join('')
