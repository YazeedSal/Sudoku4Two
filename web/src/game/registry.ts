/**
 * Games outlive their page: moves still unsent when the player goes elsewhere in the site
 * are sent all the same, and a page that comes back takes over where it left off.
 */
import type { SoloSync } from './sync'

/** What a game needs for this. Tournament play is held the same way as solo. */
export interface Held {
  readonly gameId: string
  get(): { pending: number }
  subscribe(listener: () => void): () => void
  dispose(): void
}

interface Entry {
  sync: Held
  /** Stops waiting for a detached game to finish sending. */
  stop?: () => void
}

const games = new Map<string, Entry>()

const key = (userId: string, gameId: string) => `${userId}/${gameId}`

/** The game if it is still held. It is then in use again. */
export function reuse<T extends Held = SoloSync>(userId: string, gameId: string): T | null {
  const entry = games.get(key(userId, gameId))
  if (!entry) return null
  entry.stop?.()
  entry.stop = undefined
  return entry.sync as T
}

export function hold(userId: string, sync: Held) {
  games.set(key(userId, sync.gameId), { sync })
}

/** The page is gone. The game is dropped once nothing is left to send. */
export function release(userId: string, sync: Held) {
  const id = key(userId, sync.gameId)
  const entry = games.get(id)
  if (!entry || entry.sync !== sync) return
  const drop = () => {
    if (sync.get().pending > 0) return false
    entry.stop?.()
    sync.dispose()
    games.delete(id)
    return true
  }
  if (!drop()) entry.stop = sync.subscribe(drop)
}

/** Drops a game at once, with whatever it still had to send. */
export function discard(userId: string, gameId: string) {
  const entry = games.get(key(userId, gameId))
  entry?.stop?.()
  entry?.sync.dispose()
  games.delete(key(userId, gameId))
}

export function discardAll() {
  for (const { sync, stop } of games.values()) {
    stop?.()
    sync.dispose()
  }
  games.clear()
}

export const unsentMoves = () =>
  [...games.values()].reduce((total, { sync }) => total + sync.get().pending, 0)

// A reload or a closed tab would lose them, so the browser asks first.
if (typeof window !== 'undefined') {
  window.addEventListener('beforeunload', (event) => {
    if (unsentMoves() > 0) event.preventDefault()
  })
}
