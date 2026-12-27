import { useSyncExternalStore } from 'react'
import { dismissInstall, install, installWay, subscribeInstall } from './install'
import './pwa.css'

/** An entry on the home page, only where installing works. Dismissed once, gone for good. */
export function InstallCard() {
  const way = useSyncExternalStore(subscribeInstall, installWay)
  if (!way) return null
  return (
    <section className="install" aria-labelledby="install-title">
      <h2 id="install-title">Install Sudoku4Two</h2>
      {way === 'ios' ? (
        <p>
          In Safari, tap the Share button, then <strong>Add to Home Screen</strong>.
        </p>
      ) : (
        <p>Open it like an app, and play downloaded levels without a connection.</p>
      )}
      <div className="install-actions">
        {way === 'prompt' && (
          <button type="button" onClick={() => void install()}>
            Install
          </button>
        )}
        <button type="button" onClick={dismissInstall}>
          No thanks
        </button>
      </div>
    </section>
  )
}
