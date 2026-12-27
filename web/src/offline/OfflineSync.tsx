import { useEffect } from 'react'
import { useOffline } from '../net/connection'
import { useSession } from '../session/context'
import { sendResults } from './outbox'
import { subscribeStore } from './store'

/** How often results the server would not take yet are offered again. */
export const SEND_EVERY_MS = 60_000

/** Sends waiting results whenever that may work. Draws nothing. */
export function OfflineSync() {
  const { session } = useSession()
  const offline = useOffline()
  const userId = session.status === 'signed-in' ? session.user.user_id : null

  useEffect(() => {
    if (!userId || offline) return
    const send = () => void sendResults(userId)
    let soon: ReturnType<typeof setTimeout> | undefined
    // A game just solved, or a change in another tab.
    const later = () => {
      clearTimeout(soon)
      soon = setTimeout(send, 300)
    }
    send()
    const stop = subscribeStore(later)
    const timer = setInterval(send, SEND_EVERY_MS)
    window.addEventListener('online', send)
    document.addEventListener('visibilitychange', send)
    return () => {
      stop()
      clearTimeout(soon)
      clearInterval(timer)
      window.removeEventListener('online', send)
      document.removeEventListener('visibilitychange', send)
    }
  }, [userId, offline])

  return null
}
