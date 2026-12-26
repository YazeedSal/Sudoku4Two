/**
 * Live games outlive their page: going elsewhere in the site keeps the connection, so the
 * seat is not given up by looking at another page. Each game has its own.
 */
import { createLiveGame, type LiveGame, type Snapshot } from './game'

interface Entry {
  userId: string
  game: LiveGame
  onScreen: number
  stop: () => void
}

const entries = new Map<string, Entry>()
const listeners = new Set<() => void>()
/** Games going on behind other pages, for the banner. */
let away: { gameId: string; userId: string; game: LiveGame; snapshot: Snapshot }[] = []

const key = (userId: string, gameId: string) => `${userId}/${gameId}`

function changed() {
  away = [...entries.values()]
    .filter((entry) => entry.onScreen === 0 && entry.game.get().status !== null)
    .map(({ userId, game }) => ({ gameId: game.gameId, userId, game, snapshot: game.get() }))
  listeners.forEach((listener) => listener())
}

export const subscribeAway = (listener: () => void) => {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}
export const awayGames = () => away

export function discard(userId: string, gameId: string) {
  const entry = entries.get(key(userId, gameId))
  if (!entry) return
  entry.stop()
  entry.game.dispose()
  entries.delete(key(userId, gameId))
  changed()
}

export function discardAll() {
  for (const entry of [...entries.values()]) discard(entry.userId, entry.game.gameId)
}

/** Another player signed in: what the one before held goes. */
export function discardOthers(userId: string) {
  for (const entry of [...entries.values()]) {
    if (entry.userId !== userId) discard(entry.userId, entry.game.gameId)
  }
}

/** The game, connected: the one still held, or a new one. */
export function hold(userId: string, gameId: string): LiveGame {
  let entry = entries.get(key(userId, gameId))
  if (!entry) {
    const game = createLiveGame(gameId)
    const made: Entry = { userId, game, onScreen: 0, stop: () => {} }
    made.stop = game.subscribe(() => {
      if (made.onScreen > 0) return
      // Behind another page there is nobody to ask: a connection that stopped is over.
      if (game.get().stopped) discard(userId, gameId)
      else changed()
    })
    entries.set(key(userId, gameId), made)
    entry = made
    game.start()
  }
  return entry.game
}

/** A page is showing the game. Returns what to call when it no longer does. */
export function show(userId: string, gameId: string): () => void {
  const entry = entries.get(key(userId, gameId))
  if (!entry) return () => {}
  entry.onScreen += 1
  changed()
  return () => {
    entry.onScreen -= 1
    // Not at once: the next render may show it again.
    setTimeout(() => left(entry), 0)
  }
}

function left(entry: Entry) {
  const { userId, game } = entry
  if (entry.onScreen > 0 || entries.get(key(userId, game.gameId)) !== entry) return
  const { status, stopped } = game.get()
  if (stopped || status === null || status === 'finished' || status === 'abandoned') {
    discard(userId, game.gameId)
    return
  }
  // Nobody is looking: the game must not start, and the partner sees no cursor.
  if (game.ready()) game.setReady(false)
  game.cursor(null)
  changed()
}

// A reload would lose moves not yet answered, so the browser asks first.
if (typeof window !== 'undefined') {
  window.addEventListener('beforeunload', (event) => {
    if ([...entries.values()].some(({ game }) => game.get().pending > 0)) event.preventDefault()
  })
}
