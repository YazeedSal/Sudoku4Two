import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../api/client'

export interface Polled<T> {
  data: T | null
  /** The last try failed. `data` is then what was known before. */
  error: unknown
  refresh: () => void
  /** Replaces what is known with a newer answer, from an action. */
  set: (data: T) => void
}

/** Errors that asking again will not change. */
const FINAL = ['not_found', 'forbidden', 'unauthorized']

/**
 * Asks now, and again `every` milliseconds after each answer. A hidden tab asks nothing, and
 * asks at once when it is shown again. `every` null: only now and on `refresh`.
 */
export function usePoll<T>(
  load: (signal: AbortSignal) => Promise<T>,
  every: (data: T | null) => number | null,
): Polled<T> {
  const [state, setState] = useState<{ data: T | null; error: unknown }>({
    data: null,
    error: null,
  })
  const [round, setRound] = useState(0)
  const fns = useRef({ load, every })
  useEffect(() => {
    fns.current = { load, every }
  })

  useEffect(() => {
    const hidden = () => document.visibilityState === 'hidden'
    const abort = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    let latest: T | null = null
    let asking = false

    async function ask() {
      clearTimeout(timer)
      if (asking || hidden()) return
      asking = true
      let wait: number | null
      try {
        const data = await fns.current.load(abort.signal)
        if (abort.signal.aborted) return
        latest = data
        setState({ data, error: null })
        wait = fns.current.every(data)
      } catch (error) {
        if (abort.signal.aborted) return
        setState((previous) => ({ data: previous.data, error }))
        const code = error instanceof ApiError ? error.code : null
        const after = error instanceof ApiError ? error.retryAfter : null
        wait =
          code && FINAL.includes(code)
            ? null
            : after !== null
              ? after * 1000
              : Math.max(5_000, fns.current.every(latest) ?? 5_000)
      } finally {
        asking = false
      }
      if (wait !== null && !hidden()) {
        timer = setTimeout(() => void ask(), wait)
      }
    }

    function shown() {
      if (hidden()) clearTimeout(timer)
      else void ask()
    }
    const online = () => void ask()
    document.addEventListener('visibilitychange', shown)
    window.addEventListener('online', online)
    void ask()
    return () => {
      abort.abort()
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', shown)
      window.removeEventListener('online', online)
    }
  }, [round])

  const refresh = useCallback(() => setRound((n) => n + 1), [])
  const set = useCallback((data: T) => setState({ data, error: null }), [])
  return { ...state, refresh, set }
}
