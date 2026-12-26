/**
 * The WebSocket of one live game, kept up: it joins, notices a dead connection, comes back
 * after a lost one and measures how far the local clock is from the server's. What the
 * messages mean is for game.ts. No React here.
 */
import type { ClientMessage, ServerMessage } from '../contract/live'

/** The part of WebSocket used here, so that tests can stand in for it. */
export interface Socket {
  onopen: ((event: unknown) => void) | null
  onmessage: ((event: { data: unknown }) => void) | null
  onclose: ((event: { code: number }) => void) | null
  send(data: string): void
  close(code?: number): void
}

/** Why there is no connection any more, and none will be made without being asked. */
export type Stop =
  | 'signed-out'
  | 'full'
  | 'not-found'
  | 'replaced'
  | 'too-many'
  | 'broken'
  | 'refused'
  | 'left'
  | 'closed'

export type LinkState = 'connecting' | 'open' | 'retrying'

/** Waits between tries; the last one repeats. */
export const RETRY_MS = [1_000, 2_000, 4_000, 8_000, 15_000]
export const PING_MS = 10_000
/** A ping or a join unanswered for this long means the connection is dead. */
export const DEAD_MS = 6_000
/** Another gap this soon after one is not answered at once. */
const GAP_WINDOW_MS = 10_000
/** A round trip longer than this says too little about the clock. */
const MAX_CLOCK_RTT_MS = 3_000

/** Close codes after which nothing is tried again by itself. See contract/README.md. */
const STOPS: Partial<Record<number, Stop>> = {
  1000: 'left',
  1008: 'refused',
  4400: 'broken',
  4401: 'signed-out',
  4403: 'full',
  4404: 'not-found',
  4409: 'replaced',
  4410: 'closed',
  4429: 'too-many',
}

export const liveUrl = (gameId: string) => {
  const scheme = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${scheme}//${window.location.host}/api/live/${encodeURIComponent(gameId)}`
}

interface Options {
  open: () => Socket
  /** The `last_seq` of `join`. */
  lastSeq: () => number | null
  onMessage: (message: ServerMessage) => void
  /** The state, the clock or the reason for stopping changed. */
  onChange: () => void
}

export function createLink({ open, lastSeq, onMessage, onChange }: Options) {
  let socket: Socket | null = null
  let state: LinkState = 'connecting'
  let stopped: Stop | null = null
  let disposed = false
  let tries = 0
  let lastGap = -Infinity
  let retry: ReturnType<typeof setTimeout> | undefined
  let dead: ReturnType<typeof setTimeout> | undefined
  let beat: ReturnType<typeof setInterval> | undefined
  let pingId = 0
  let pingSentAt = 0
  /** Server time minus local time. */
  let offset = 0
  let measured = false

  function setOffset(next: number) {
    if (Math.abs(next - offset) < 50) return
    offset = next
    onChange()
  }

  function forget() {
    clearTimeout(dead)
    clearInterval(beat)
    dead = undefined
    if (!socket) return
    socket.onopen = socket.onmessage = socket.onclose = null
    socket.close(1000)
    socket = null
  }

  function expectAnswer() {
    dead ??= setTimeout(() => {
      dead = undefined
      lost()
    }, DEAD_MS)
  }

  function send(message: ClientMessage): boolean {
    if (!socket || state !== 'open') return false
    socket.send(JSON.stringify(message))
    return true
  }

  function ping() {
    if (state !== 'open') return
    pingSentAt = Date.now()
    send({ type: 'ping', ping_id: ++pingId })
    expectAnswer()
  }

  function received(text: unknown) {
    let message: ServerMessage
    try {
      message = JSON.parse(String(text)) as ServerMessage
    } catch {
      return
    }
    // Anything heard shows that the connection lives.
    clearTimeout(dead)
    dead = undefined
    if (message.type === 'pong') {
      const rtt = Date.now() - pingSentAt
      if (message.ping_id === pingId && rtt <= MAX_CLOCK_RTT_MS) {
        measured = true
        setOffset(Date.parse(message.server_time) + rtt / 2 - Date.now())
      }
      return
    }
    // Better than nothing until a ping has been answered.
    if ('server_time' in message && !measured) {
      setOffset(Date.parse(message.server_time) - Date.now())
    }
    if (message.type === 'state' && state !== 'open') {
      state = 'open'
      tries = 0
      clearInterval(beat)
      beat = setInterval(ping, PING_MS)
      onMessage(message)
      ping()
      onChange()
      return
    }
    // `joined` comes before the state, and the join is not done until both are there.
    if (state !== 'open' && message.type === 'joined') expectAnswer()
    onMessage(message)
  }

  function connect() {
    if (disposed || stopped) return
    clearTimeout(retry)
    retry = undefined
    forget()
    const next = open()
    socket = next
    next.onopen = () => next.send(JSON.stringify({ type: 'join', last_seq: lastSeq() }))
    next.onmessage = (event) => received(event.data)
    next.onclose = (event) => {
      const reason = STOPS[event.code]
      if (reason) stop(reason)
      else lost()
    }
    expectAnswer()
  }

  function again(delay: number) {
    state = 'retrying'
    clearTimeout(retry)
    retry = setTimeout(connect, delay)
    onChange()
  }

  function lost() {
    if (disposed || stopped) return
    forget()
    again(RETRY_MS[Math.min(tries++, RETRY_MS.length - 1)])
  }

  function stop(why: Stop) {
    if (disposed || stopped) return
    stopped = why
    clearTimeout(retry)
    retry = undefined
    forget()
    onChange()
  }

  /** Now rather than after the wait; a connection that seems fine is checked. */
  function check() {
    if (disposed || stopped) return
    if (retry !== undefined) connect()
    else ping()
  }

  const onVisible = () => {
    if (document.visibilityState === 'visible') check()
  }
  window.addEventListener('online', check)
  window.addEventListener('offline', lost)
  document.addEventListener('visibilitychange', onVisible)

  return {
    start: connect,
    send,
    state: () => state,
    stopped: () => stopped,
    /** Milliseconds to add to local time to get the server's. */
    offset: () => offset,
    stop,
    retryNow: check,
    /** Asks for the whole state again, after something was missed. */
    resync() {
      if (disposed || stopped) return
      const repeated = Date.now() - lastGap < GAP_WINDOW_MS
      lastGap = Date.now()
      if (repeated) return lost()
      state = 'retrying'
      connect()
      onChange()
    },
    /** After `stopped`: connects again because the player asked. */
    restart() {
      if (disposed || !stopped) return
      stopped = null
      state = 'connecting'
      tries = 0
      connect()
      onChange()
    },
    dispose() {
      disposed = true
      clearTimeout(retry)
      forget()
      window.removeEventListener('online', check)
      window.removeEventListener('offline', lost)
      document.removeEventListener('visibilitychange', onVisible)
    },
  }
}
