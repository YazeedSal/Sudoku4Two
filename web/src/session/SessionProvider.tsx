import { useEffect, useState, type ReactNode } from 'react'
import { SessionContext } from './context'
import { createSessionStore } from './store'

export function SessionProvider({ children }: { children: ReactNode }) {
  const [store] = useState(createSessionStore)

  useEffect(() => {
    const stop = store.watch()
    void store.refresh()
    // Another tab may have signed in or out in the meantime.
    const onVisible = () => {
      if (document.visibilityState === 'visible') void store.refresh()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      stop()
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [store])

  return <SessionContext value={store}>{children}</SessionContext>
}
