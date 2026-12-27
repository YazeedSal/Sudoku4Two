/**
 * Registers the service worker of the production build, and says when a newer version of
 * the site is ready. Nothing reloads unless the player asks.
 */

/** How often an open page looks for a newer version. */
export const CHECK_EVERY_MS = 60 * 60_000

let ready = false
/** This tab asked for the new version, so it reloads as soon as that has taken over. */
let asked = false
let registration: ServiceWorkerRegistration | null = null
const listeners = new Set<() => void>()

export const updateReady = () => ready

export function subscribeUpdate(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

function announce() {
  ready = true
  listeners.forEach((listener) => listener())
}

export function applyUpdate() {
  asked = true
  const waiting = registration?.waiting
  if (waiting) waiting.postMessage({ type: 'SKIP_WAITING' })
  // Another tab has switched already.
  else window.location.reload()
}

function watch(found: ServiceWorkerRegistration) {
  registration = found
  // An installed worker beside a controlling one is a newer version. The first one is not.
  const installed = () => {
    if (found.waiting && navigator.serviceWorker.controller) announce()
  }
  installed()
  found.addEventListener('updatefound', () => {
    found.installing?.addEventListener('statechange', installed)
  })
  const check = () => {
    if (document.visibilityState === 'visible') found.update().catch(() => {})
  }
  document.addEventListener('visibilitychange', check)
  window.addEventListener('online', check)
  setInterval(check, CHECK_EVERY_MS)
}

export function registerServiceWorker() {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return
  let controlled = navigator.serviceWorker.controller !== null
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (asked) window.location.reload()
    // Another tab switched versions: this one still runs the old page.
    else if (controlled) announce()
    controlled = true
  })
  // Fails in some private windows: the site then simply needs a connection.
  navigator.serviceWorker.register('/sw.js').then(watch, () => {})
}
