import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { installPush } from './worker'

const FIREFOX = 'Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0'
const CHROME =
  'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36'
const IPHONE_APP =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148'

const browser = (userAgent: string) => vi.stubGlobal('navigator', { userAgent })
beforeEach(() => browser(FIREFOX))
afterEach(() => vi.unstubAllGlobals())

const page = (path: string, visibility = 'visible') => ({
  url: `https://site.example${path}`,
  visibilityState: visibility,
  focus: vi.fn(async () => {}),
  postMessage: vi.fn(),
})

function worker(pages: ReturnType<typeof page>[] = []) {
  const listeners = new Map<string, (event: object) => void>()
  const scope = {
    addEventListener: (type: string, listener: (event: object) => void) =>
      listeners.set(type, listener),
    clients: { matchAll: vi.fn(async () => pages), openWindow: vi.fn(async () => {}) },
    registration: {
      showNotification: vi.fn(async () => {}),
      pushManager: { subscribe: vi.fn() },
    },
  }
  installPush(scope)
  async function fire(type: string, event: object) {
    const waits: Promise<unknown>[] = []
    listeners.get(type)!({ ...event, waitUntil: (work: Promise<unknown>) => waits.push(work) })
    await Promise.all(waits)
  }
  const push = (payload: unknown) => fire('push', { data: { json: () => payload } })
  return { scope, listeners, fire, push }
}

const INVITE = { title: 'Game invite', body: 'ada invites you.', path: '/friends?invite=i1' }
const CUP = { title: 'Tournament', body: 'Friday starts soon.', path: '/tournaments/t1' }

test('installs only the three listeners', () => {
  expect([...worker().listeners.keys()]).toEqual([
    'push',
    'notificationclick',
    'pushsubscriptionchange',
  ])
})

test('shows what arrives when no page is visible', async () => {
  const hidden = page('/', 'hidden')
  const { scope, push } = worker([hidden])
  await push(INVITE)
  expect(scope.registration.showNotification).toHaveBeenCalledWith('Game invite', {
    body: 'ada invites you.',
    tag: INVITE.path,
    data: { pushPath: INVITE.path },
  })
  expect(hidden.postMessage).not.toHaveBeenCalled()
})

test('an invite is left to the page that is visible', async () => {
  const visible = page('/practice')
  const { scope, push } = worker([visible])
  await push(INVITE)
  expect(scope.registration.showNotification).not.toHaveBeenCalled()
  expect(visible.postMessage).toHaveBeenCalledWith({ type: 'push:received' })
})

test.each([
  ['Chrome', CHROME, 0],
  ['the iPhone home screen', IPHONE_APP, 1],
])('on a visible page %s shows an invite %#', async (_name, userAgent, times) => {
  browser(userAgent)
  const { scope, push } = worker([page('/practice')])
  await push(INVITE)
  expect(scope.registration.showNotification).toHaveBeenCalledTimes(times)
})

test.each([
  ['/practice', true],
  ['/tournaments', true],
  ['/tournaments/t10', true],
  ['/tournaments/t1', false],
  ['/tournaments/t1/play', false],
])('a tournament while %s is open: shown is %s', async (at, shown) => {
  const { scope, push } = worker([page(at)])
  await push(CUP)
  expect(scope.registration.showNotification).toHaveBeenCalledTimes(shown ? 1 : 0)
})

test.each([
  'https://evil.example/',
  '//evil.example/',
  '/\\evil.example',
  5,
  undefined,
])('a path that leads elsewhere (%s) becomes the home page', async (path) => {
  const { scope, push } = worker()
  await push({ ...CUP, path })
  expect(scope.registration.showNotification).toHaveBeenCalledWith(
    'Tournament',
    expect.objectContaining({ data: { pushPath: '/' } }),
  )
})

test('an unreadable message still shows something', async () => {
  const { scope, fire } = worker()
  await fire('push', { data: null })
  expect(scope.registration.showNotification).toHaveBeenCalledWith(
    'Sudoku4Two',
    expect.objectContaining({ body: 'There is something new.' }),
  )
})

const click = (pushPath?: unknown) => ({
  notification: { data: pushPath === undefined ? undefined : { pushPath }, close: vi.fn() },
})

test('pressing it focuses the open page and sends it there', async () => {
  const hidden = page('/', 'hidden')
  const visible = page('/practice')
  const { scope, fire } = worker([hidden, visible])
  await fire('notificationclick', click(CUP.path))
  expect(visible.focus).toHaveBeenCalled()
  expect(visible.postMessage).toHaveBeenCalledWith({ type: 'push:open', path: CUP.path })
  expect(hidden.postMessage).not.toHaveBeenCalled()
  expect(scope.clients.openWindow).not.toHaveBeenCalled()
})

test('pressing it opens the site if no page is open', async () => {
  const { scope, fire } = worker()
  await fire('notificationclick', click(INVITE.path))
  expect(scope.clients.openWindow).toHaveBeenCalledWith(INVITE.path)
  await fire('notificationclick', click('//evil.example'))
  expect(scope.clients.openWindow).toHaveBeenLastCalledWith('/')
})

test("another part's notification is left alone", async () => {
  const { scope, fire } = worker()
  const event = click()
  await fire('notificationclick', event)
  expect(event.notification.close).not.toHaveBeenCalled()
  expect(scope.clients.openWindow).not.toHaveBeenCalled()
})

const subscription = (endpoint: string) => ({
  endpoint,
  options: { userVisibleOnly: true },
  toJSON: () => ({ keys: { p256dh: 'p', auth: 'a' } }),
  unsubscribe: vi.fn(async () => true),
})

test('a new address replaces the old one on the server', async () => {
  const fetch = vi.fn(async () => new Response('{}'))
  vi.stubGlobal('fetch', fetch)
  const { scope, fire } = worker()
  const fresh = subscription('https://push.example/new')
  scope.registration.pushManager.subscribe.mockResolvedValue(fresh)
  await fire('pushsubscriptionchange', { oldSubscription: subscription('https://push.example/old') })
  const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit]
  expect(url).toBe('/api/push/subscriptions')
  expect(JSON.parse(String(init.body))).toEqual({
    endpoint: fresh.endpoint,
    keys: { p256dh: 'p', auth: 'a' },
    replaces: 'https://push.example/old',
  })
  expect(fresh.unsubscribe).not.toHaveBeenCalled()
})

test('a new address the server does not take is given up', async () => {
  vi.stubGlobal('fetch', async () => new Response('{}', { status: 404 }))
  const { fire } = worker()
  const fresh = subscription('https://push.example/new')
  await fire('pushsubscriptionchange', {
    oldSubscription: subscription('https://push.example/old'),
    newSubscription: fresh,
  })
  expect(fresh.unsubscribe).toHaveBeenCalled()
})

test('without the old address nothing is done', async () => {
  const { scope, fire } = worker()
  await fire('pushsubscriptionchange', {})
  expect(scope.registration.pushManager.subscribe).not.toHaveBeenCalled()
})
