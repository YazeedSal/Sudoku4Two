import { useCallback, useEffect, useState } from 'react'

/**
 * One request for what a page shows. It is made again when `key` changes or on `reload`;
 * after `reload` the old data stays until the new has arrived.
 */
export function useLoad<T>(key: string, load: (signal: AbortSignal) => Promise<T>) {
  const [state, setState] = useState<{ key: string; data: T | null; error: unknown }>({
    key,
    data: null,
    error: null,
  })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const abort = new AbortController()
    load(abort.signal).then(
      (data) => {
        if (!abort.signal.aborted) setState({ key, data, error: null })
      },
      (error: unknown) => {
        if (abort.signal.aborted) return
        setState((before) => ({ key, data: before.key === key ? before.data : null, error }))
      },
    )
    return () => abort.abort()
    // `load` is a new function on every render: `key` says when what it asks for changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt])

  const reload = useCallback(() => {
    setState((before) => ({ ...before, error: null }))
    setAttempt((n) => n + 1)
  }, [])
  const current = state.key === key ? state : null
  return { data: current?.data ?? null, error: current?.error ?? null, reload }
}
