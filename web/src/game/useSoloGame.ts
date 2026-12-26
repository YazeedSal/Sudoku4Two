import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { api, ApiError } from '../api/client'
import { hold, release, reuse } from './registry'
import { createSoloSync, restTransport, type SoloSync } from './sync'
import type { Difficulty, Id, SoloGame } from '../contract/rest'

/** A tab hidden for this long pauses the game. */
export const HIDDEN_PAUSE_MS = 30_000
/** How often the game is asked for while it is on screen, so that thinking is counted. */
export const KEEP_ALIVE_MS = 60_000

/** What never changes about a game. */
export interface GameFacts {
  gameId: Id
  levelId: Id
  difficulty: Difficulty
  showMistakes: boolean
  mistakeLimit: number | null
}

const facts = new WeakMap<SoloSync, GameFacts>()

function describe(game: SoloGame): GameFacts {
  return {
    gameId: game.game_id,
    levelId: game.level_id,
    difficulty: game.difficulty,
    showMistakes: game.show_mistakes,
    mistakeLimit: game.mistake_limit,
  }
}

export type Loading =
  | { status: 'loading' }
  | { status: 'error'; error: unknown; retry: () => void }
  | { status: 'ready'; sync: SoloSync; facts: GameFacts }

/** Loads a game, or takes up the one still held from before. */
export function useLoadedGame(userId: string, gameId: string): Loading {
  const [state, setState] = useState<Loading>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const retry = useCallback(() => {
    setState({ status: 'loading' })
    setAttempt((n) => n + 1)
  }, [])

  useEffect(() => {
    const abort = new AbortController()
    let sync = reuse(userId, gameId)
    const ready = (loaded: SoloSync) =>
      setState({ status: 'ready', sync: loaded, facts: facts.get(loaded)! })
    if (sync) {
      sync.retryNow()
      sync.refresh()
      ready(sync)
    } else {
      api('getGame', { params: { game_id: gameId }, signal: abort.signal }).then(
        (game) => {
          if (abort.signal.aborted) return
          sync = createSoloSync(game, restTransport(gameId))
          facts.set(sync, describe(game))
          hold(userId, sync)
          ready(sync)
        },
        (error: unknown) => {
          if (!abort.signal.aborted) setState({ status: 'error', error, retry })
        },
      )
    }
    return () => {
      abort.abort()
      if (sync) release(userId, sync)
    }
  }, [userId, gameId, attempt, retry])

  // A connection that comes back is worth another try.
  const unreachable =
    state.status === 'error' &&
    state.error instanceof ApiError &&
    state.error.code === 'network_error'
  useEffect(() => {
    if (!unreachable) return
    window.addEventListener('online', retry)
    return () => window.removeEventListener('online', retry)
  }, [unreachable, retry])

  return state
}

/**
 * The game's snapshot, and what a page on screen does for it: keeps the server's clock
 * counting, pauses a tab left hidden, and tries again when the connection returns.
 */
export function useSoloGame(sync: SoloSync) {
  const snapshot = useSyncExternalStore(sync.subscribe, sync.get)
  const running = snapshot.status === 'active' && !snapshot.paused

  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') sync.refresh()
    }, KEEP_ALIVE_MS)
    return () => clearInterval(timer)
  }, [sync, running])

  useEffect(() => {
    let hiddenAt: number | null = null
    let timer: ReturnType<typeof setTimeout> | undefined
    const pause = () => sync.setPaused(true)
    function visibility() {
      clearTimeout(timer)
      if (document.visibilityState === 'hidden') {
        hiddenAt = Date.now()
        timer = setTimeout(pause, HIDDEN_PAUSE_MS)
        return
      }
      // Browsers slow the timers of hidden tabs, so look at the time as well.
      if (hiddenAt !== null && Date.now() - hiddenAt >= HIDDEN_PAUSE_MS) pause()
      hiddenAt = null
      sync.retryNow()
      sync.refresh()
    }
    const online = () => sync.retryNow()
    document.addEventListener('visibilitychange', visibility)
    window.addEventListener('online', online)
    return () => {
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', visibility)
      window.removeEventListener('online', online)
    }
  }, [sync])

  return snapshot
}
