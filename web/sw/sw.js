/*
 * The service worker: keeps the built pages and assets, so that the site opens without a
 * connection at any address. The build puts VERSION and FILES above this text (see
 * vite.config.ts). It is not used by `npm run dev`.
 *
 * It only ever answers GET requests for the files of the build. Nothing under /api/ passes
 * through it: no answer about a player is kept, and nothing that changes something is touched.
 */
/* global VERSION, FILES */
import { installPush } from '../src/push/worker.ts'

const PREFIX = 's4t-app-'
const CACHE = PREFIX + VERSION

// All of this version, or none of it: a half-kept version would not work offline.
async function keepBuild() {
  const cache = await caches.open(CACHE)
  await Promise.all(
    FILES.map(async (file) => {
      const response = await fetch(file, { cache: 'reload' })
      // A missing file answered with the page itself must not be kept as the file.
      const page = response.headers.get('content-type')?.includes('text/html')
      if (!response.ok || (page && !file.endsWith('.html'))) throw new Error(`No ${file}`)
      await cache.put(file, response)
    }),
  )
}

// The version before this one is kept: a tab still running it may ask for its files.
async function dropOld() {
  const older = (await caches.keys()).filter((name) => name.startsWith(PREFIX) && name !== CACHE)
  await Promise.all(older.slice(0, -1).map((name) => caches.delete(name)))
}

async function answer(request) {
  const cache = await caches.open(CACHE)
  const { pathname } = new URL(request.url)
  const kept = await cache.match(pathname, { ignoreSearch: true })
  if (kept) return kept
  // Every address of the site is the one page, which reads the address itself.
  if (request.mode === 'navigate') return (await cache.match('/index.html')) ?? fetch(request)
  return (await caches.match(pathname, { ignoreSearch: true })) ?? fetch(request)
}

// A new version waits until the page asks for it, or until no tab is open: an open game is
// never changed under its player.
self.addEventListener('install', (event) => event.waitUntil(keepBuild()))

self.addEventListener('activate', (event) =>
  event.waitUntil(dropOld().then(() => self.clients.claim())),
)

self.addEventListener('message', (event) => {
  if (event.data?.type === 'SKIP_WAITING') void self.skipWaiting()
})

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET') return
  const url = new URL(request.url)
  if (url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return
  event.respondWith(answer(request))
})

// Notifications: their own listeners, nothing of the above.
installPush(self)
