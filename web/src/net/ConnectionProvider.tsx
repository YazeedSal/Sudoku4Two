import { useEffect, useState, type ReactNode } from 'react'
import { watchReachability } from '../api/client'
import { useSession } from '../session/context'
import { OfflineContext } from './connection'

/** How often a server that did not answer is asked again. */
export const PROBE_MS = 5_000

/**
 * Notices when the server cannot be reached and when it can again. While it cannot, a
 * small request asks now and then, so that pages come back by themselves.
 */
export function ConnectionProvider({ children }: { children: ReactNode }) {
  const { session, refresh } = useSession()
  const [reached, setReached] = useState(true)
  const [browser, setBrowser] = useState(() => navigator.onLine)
  const unknown = session.status === 'unreachable'
  const offline = !browser || !reached || unknown

  useEffect(() => watchReachability(setReached), [])

  useEffect(() => {
    const change = () => setBrowser(navigator.onLine)
    window.addEventListener('online', change)
    window.addEventListener('offline', change)
    return () => {
      window.removeEventListener('online', change)
      window.removeEventListener('offline', change)
    }
  }, [])

  useEffect(() => {
    if (!offline) return
    let asking = false
    async function probe() {
      if (asking || document.visibilityState === 'hidden') return
      asking = true
      try {
        const response = await fetch('/api/health', { method: 'GET' })
        if (response.ok) {
          setReached(true)
          setBrowser(true)
          if (unknown) await refresh()
        }
      } catch {
        // Still away.
      } finally {
        asking = false
      }
    }
    const timer = setInterval(() => void probe(), PROBE_MS)
    window.addEventListener('online', probe)
    document.addEventListener('visibilitychange', probe)
    return () => {
      clearInterval(timer)
      window.removeEventListener('online', probe)
      document.removeEventListener('visibilitychange', probe)
    }
  }, [offline, unknown, refresh])

  return <OfflineContext value={offline}>{children}</OfflineContext>
}
