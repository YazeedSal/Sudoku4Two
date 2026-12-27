/** What this browser can do, and its subscription at the push service. */

export type Support = 'ready' | 'blocked' | 'unsupported' | 'install-first'

export function support(): Support {
  // iPadOS says it is a Mac, but a Mac has no touch screen.
  const apple =
    /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.userAgent.includes('Macintosh') && navigator.maxTouchPoints > 1)
  const installed =
    (navigator as { standalone?: boolean }).standalone === true ||
    window.matchMedia?.('(display-mode: standalone)').matches === true
  // Safari on iPhone offers push only to sites opened from the home screen.
  if (apple && !installed) return 'install-first'
  if (!navigator.serviceWorker || !('PushManager' in window) || !('Notification' in window)) {
    return 'unsupported'
  }
  return Notification.permission === 'denied' ? 'blocked' : 'ready'
}

/** The page has no service worker (yet). */
export class NotReady extends Error {}

async function worker(): Promise<ServiceWorkerRegistration | null> {
  // `ready` alone would wait for ever where nothing registers a worker.
  if (!(await navigator.serviceWorker.getRegistration())) return null
  return navigator.serviceWorker.ready
}

export async function current(): Promise<PushSubscription | null> {
  return (await (await worker())?.pushManager.getSubscription()) ?? null
}

function bytes(base64url: string): Uint8Array<ArrayBuffer> {
  const text = atob(base64url.replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from(text, (char) => char.charCodeAt(0))
}

function sameKey(subscription: PushSubscription, key: Uint8Array): boolean {
  const used = subscription.options?.applicationServerKey
  if (!used) return false
  const other = new Uint8Array(used)
  return other.length === key.length && other.every((byte, i) => byte === key[i])
}

/** The browser's subscription for this server's key, made if there is none. */
export async function subscribe(publicKey: string): Promise<PushSubscription> {
  const registration = await worker()
  if (!registration) throw new NotReady()
  const key = bytes(publicKey)
  const existing = await registration.pushManager.getSubscription()
  if (existing && sameKey(existing, key)) return existing
  // Made with a key the server no longer has: it would be of no use.
  await existing?.unsubscribe()
  return registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key })
}
