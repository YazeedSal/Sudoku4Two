import { useSyncExternalStore } from 'react'
import { applyUpdate, subscribeUpdate, updateReady } from './register'
import './pwa.css'

/** Offered where there is no board: a reload in the middle of a game would be a nuisance. */
export function UpdateNotice() {
  const ready = useSyncExternalStore(subscribeUpdate, updateReady)
  if (!ready) return null
  return (
    <p className="update-notice" role="status">
      A new version is ready.
      <button type="button" onClick={applyUpdate}>
        Reload
      </button>
    </p>
  )
}
