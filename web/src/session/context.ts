import { createContext, useContext, useSyncExternalStore } from 'react'
import type { Session, SessionStore } from './store'

export const SessionContext = createContext<SessionStore | null>(null)

/**
 * The session and what can be done with it. Game pages call `ensurePlayer()` when play
 * starts: it returns the current user, or makes a guest.
 */
export function useSession(): { session: Session } & Omit<
  SessionStore,
  'get' | 'subscribe' | 'watch'
> {
  const store = useContext(SessionContext)
  if (!store) throw new Error('useSession needs a SessionProvider')
  const session = useSyncExternalStore(store.subscribe, store.get)
  return { ...store, session }
}
