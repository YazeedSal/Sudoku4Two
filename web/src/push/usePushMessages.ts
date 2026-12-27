import { useEffect } from 'react'
import { useNavigate } from 'react-router'
import { safePath } from '../safePath'
import { useSocial } from '../social/context'
import type { PageMessage } from './worker'

/** What the service worker tells this page: something arrived, or a notification was pressed. */
export function usePushMessages() {
  const navigate = useNavigate()
  const { refresh } = useSocial()

  useEffect(() => {
    const workers = navigator.serviceWorker
    if (!workers) return
    const listen = (event: MessageEvent<PageMessage>) => {
      if (event.data?.type === 'push:received') void refresh()
      if (event.data?.type === 'push:open') {
        const path = safePath(event.data.path)
        if (path) navigate(path)
      }
    }
    workers.addEventListener('message', listen)
    // Without this, messages sent before the page has loaded stay queued.
    workers.startMessages?.()
    return () => workers.removeEventListener('message', listen)
  }, [navigate, refresh])
}
