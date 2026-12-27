/**
 * The service worker's part of notifications. It installs its own listeners and touches
 * nothing else, so that it can live in any worker:
 *
 *   import { installPush } from '../push/worker'
 *   installPush(self)
 *
 * The messages come from api/app/push/webpush.py: {title, body, path}.
 */
import { safePath } from '../safePath'

// Only what is used here: the compiler's worker types cannot be loaded next to the page's.
interface WindowClient {
  url: string
  visibilityState: string
  focus: () => Promise<unknown>
  postMessage: (message: PageMessage) => void
}

interface Subscription {
  endpoint: string
  options: object
  toJSON: () => { keys?: Record<string, string> }
  unsubscribe: () => Promise<boolean>
}

interface Scope {
  addEventListener: (type: string, listener: (event: never) => void) => void
  clients: {
    matchAll: (options: { type: 'window'; includeUncontrolled: boolean }) => Promise<WindowClient[]>
    openWindow: (url: string) => Promise<unknown>
  }
  registration: {
    showNotification: (title: string, options: object) => Promise<void>
    pushManager: { subscribe: (options: object) => Promise<Subscription> }
  }
}

interface Waiting {
  waitUntil: (work: Promise<unknown>) => void
}

/** What the worker tells an open page (see usePushMessages.ts). */
export type PageMessage = { type: 'push:received' } | { type: 'push:open'; path: string }

export interface PushPayload {
  title: string
  body: string
  path: string
}

function read(data: { json: () => unknown } | null): PushPayload {
  // Something must be shown for every message, also for one that cannot be read.
  const fallback = { title: 'Sudoku4Two', body: 'There is something new.', path: '/' }
  try {
    const { title, body, path } = data!.json() as Record<string, unknown>
    if (typeof title !== 'string' || typeof body !== 'string') return fallback
    return { title, body, path: (typeof path === 'string' && safePath(path)) || '/' }
  } catch {
    return fallback
  }
}

/** Whether a visible page already shows what the notification would say. */
function alreadyShown(path: string, visible: WindowClient[]): boolean {
  const { pathname, searchParams } = new URL(path, 'https://site.invalid')
  // An invite has its notice on every page of the site.
  if (searchParams.has('invite')) return visible.length > 0
  // Anything else only where it is about: its page and the pages under it.
  return visible.some((client) => {
    const at = new URL(client.url).pathname
    return pathname !== '/' && (at === pathname || at.startsWith(`${pathname}/`))
  })
}

/**
 * Safari takes the permission away after three messages without a notification, also when
 * the page is open. There one too many is better than none ever again.
 */
export const mustShow = (userAgent: string) =>
  /AppleWebKit/.test(userAgent) && !/Chrom(e|ium)|Android/.test(userAgent)

export function installPush(target: object): void {
  const scope = target as Scope
  const windows = () => scope.clients.matchAll({ type: 'window', includeUncontrolled: true })

  async function received(payload: PushPayload) {
    const visible = (await windows()).filter((c) => c.visibilityState === 'visible')
    visible.forEach((client) => client.postMessage({ type: 'push:received' }))
    if (alreadyShown(payload.path, visible) && !mustShow(navigator.userAgent)) return
    await scope.registration.showNotification(payload.title, {
      body: payload.body,
      // A repeat takes the place of the one before.
      tag: payload.path,
      data: { pushPath: payload.path },
    })
  }

  async function open(path: string) {
    const found = await windows()
    const client = found.find((c) => c.visibilityState === 'visible') ?? found[0]
    if (!client) {
      await scope.clients.openWindow(path)
      return
    }
    // The page moves itself: loading it anew would interrupt a game.
    client.postMessage({ type: 'push:open', path })
    await client.focus().catch(() => {})
  }

  async function renewed(old: Subscription, fresh: Subscription | null) {
    const subscription = fresh ?? (await scope.registration.pushManager.subscribe(old.options))
    const response = await fetch('/api/push/subscriptions', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        endpoint: subscription.endpoint,
        keys: subscription.toJSON().keys,
        replaces: old.endpoint,
      }),
    })
    // Signed out, or somebody else is signed in now: this device is not to be reached.
    if (!response.ok) await subscription.unsubscribe()
  }

  scope.addEventListener(
    'push',
    (event: Waiting & { data: { json: () => unknown } | null }) => {
      event.waitUntil(received(read(event.data)))
    },
  )

  scope.addEventListener(
    'notificationclick',
    (event: Waiting & { notification: { data?: { pushPath?: unknown }; close: () => void } }) => {
      const path = event.notification.data?.pushPath
      // Not one of ours: the worker's other parts may show their own.
      if (typeof path !== 'string') return
      event.notification.close()
      event.waitUntil(open(safePath(path) ?? '/'))
    },
  )

  scope.addEventListener(
    'pushsubscriptionchange',
    (
      event: Waiting & {
        oldSubscription?: Subscription | null
        newSubscription?: Subscription | null
      },
    ) => {
      // Without the old one there is no telling whose this device was.
      if (event.oldSubscription) {
        event.waitUntil(renewed(event.oldSubscription, event.newSubscription ?? null))
      }
    },
  )
}
