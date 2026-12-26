import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { ApiError } from '../api/client'
import { hold, release, reuse } from '../game/registry'
import { createPlaySync, playTransport, type PlaySync } from './playSync'

export type Loading =
  | { status: 'loading' }
  | { status: 'error'; error: unknown; retry: () => void }
  | { status: 'ready'; sync: PlaySync }

/** Loads the player's place in a tournament, or takes up the one still held from before. */
export function useLoadedPlay(userId: string, tournamentId: string): Loading {
  const [state, setState] = useState<Loading>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const retry = useCallback(() => {
    setState({ status: 'loading' })
    setAttempt((n) => n + 1)
  }, [])

  useEffect(() => {
    let gone = false
    let sync = reuse<PlaySync>(userId, `tournament:${tournamentId}`)
    const transport = playTransport(tournamentId)
    const ready = (loaded: PlaySync) => setState({ status: 'ready', sync: loaded })
    if (sync) {
      sync.refresh()
      ready(sync)
    } else {
      transport.get().then(
        (play) => {
          if (gone) return
          sync = createPlaySync(play, transport)
          hold(userId, sync)
          ready(sync)
        },
        (error: unknown) => {
          if (!gone) setState({ status: 'error', error, retry })
        },
      )
    }
    return () => {
      gone = true
      if (sync) release(userId, sync)
    }
  }, [userId, tournamentId, attempt, retry])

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

export function usePlay(sync: PlaySync) {
  const snapshot = useSyncExternalStore(sync.subscribe, sync.get)

  useEffect(() => {
    const visibility = () => {
      if (document.visibilityState === 'visible') sync.refresh()
    }
    const online = () => sync.retryNow()
    document.addEventListener('visibilitychange', visibility)
    window.addEventListener('online', online)
    return () => {
      document.removeEventListener('visibilitychange', visibility)
      window.removeEventListener('online', online)
    }
  }, [sync])

  return snapshot
}
