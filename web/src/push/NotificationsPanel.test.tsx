import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ACCOUNT, GUEST, fail, ok, stubServer, visit } from '../test-server'

const PUSH = 'GET /api/push'
const SETTINGS = 'GET /api/notifications/settings'
const CHANGE = 'PATCH /api/notifications/settings'
const ADD = 'POST /api/push/subscriptions'
const REMOVE = 'POST /api/push/subscriptions/remove'

const ENDPOINT = 'https://fcm.googleapis.com/fcm/send/abc'
const KEY = 'BAQD' // three bytes are enough for a browser that is made up
const listed = { subscription_id: 's1', endpoint: ENDPOINT, created_at: '2026-12-26T10:00:00Z' }
const state = (subscriptions = [] as (typeof listed)[]) =>
  ok({ available: true, public_key: KEY, subscriptions })

afterEach(() => {
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'serviceWorker')
  Reflect.deleteProperty(navigator, 'userAgent')
})

/** A browser with push. `answer` is what its owner says when asked. */
function browser({
  permission = 'default' as NotificationPermission,
  answer = 'granted' as NotificationPermission,
  subscribed = false,
  registered = true,
} = {}) {
  let subscription: object | null = null
  const make = () => ({
    endpoint: ENDPOINT,
    options: { applicationServerKey: new Uint8Array([4, 4, 3]).buffer },
    toJSON: () => ({ keys: { p256dh: 'p'.repeat(87), auth: 'a'.repeat(22) } }),
    unsubscribe: vi.fn(async () => {
      subscription = null
      return true
    }),
  })
  if (subscribed) subscription = make()
  const pushManager = {
    getSubscription: vi.fn(async () => subscription),
    subscribe: vi.fn(async () => (subscription = make())),
  }
  const notification = {
    permission,
    requestPermission: vi.fn(async () => (notification.permission = answer)),
  }
  vi.stubGlobal('Notification', notification)
  vi.stubGlobal('PushManager', class {})
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true,
    value: {
      getRegistration: async () => (registered ? {} : undefined),
      ready: Promise.resolve({ pushManager }),
      addEventListener() {},
      removeEventListener() {},
    },
  })
  return { notification, pushManager, has: () => subscription !== null }
}

function open(routes: Parameters<typeof stubServer>[0] = {}) {
  const server = stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    [PUSH]: state(),
    [SETTINGS]: ok({ invites: true, tournaments: true }),
    ...routes,
  })
  visit('/account')
  return server
}

const button = (name: string) => screen.findByRole('button', { name })
const heading = () => screen.queryByRole('heading', { name: 'Notifications' })

test('loading the page asks the browser nothing', async () => {
  const { notification, pushManager } = browser()
  open()
  await button('Turn on for this device')
  expect(notification.requestPermission).not.toHaveBeenCalled()
  expect(pushManager.subscribe).not.toHaveBeenCalled()
})

test('turning on asks, subscribes and tells the server', async () => {
  const { notification, pushManager } = browser()
  const server = open({ [ADD]: ok(listed) })
  const on = await button('Turn on for this device')
  server.routes[PUSH] = state([listed])
  await userEvent.click(on)
  expect(await button('Turn off for this device')).toBeInTheDocument()
  expect(notification.requestPermission).toHaveBeenCalledOnce()
  expect(pushManager.subscribe).toHaveBeenCalledWith({
    userVisibleOnly: true,
    applicationServerKey: new Uint8Array([4, 4, 3]),
  })
  expect(server.calls(ADD)[0].body).toEqual({
    endpoint: ENDPOINT,
    keys: { p256dh: 'p'.repeat(87), auth: 'a'.repeat(22) },
    replaces: null,
  })
})

test('a refusal is accepted', async () => {
  const { pushManager } = browser({ answer: 'default' })
  const server = open()
  await userEvent.click(await button('Turn on for this device'))
  expect(await screen.findByText(/they stay off/)).toBeInTheDocument()
  expect(pushManager.subscribe).not.toHaveBeenCalled()
  expect(server.calls()).not.toContainEqual(expect.objectContaining({ call: ADD }))
})

test('blocked: says how to change it', async () => {
  browser({ permission: 'denied' })
  open()
  expect(await screen.findByText(/blocks notifications/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /for this device/ })).not.toBeInTheDocument()
})

test('a browser without push', async () => {
  open()
  expect(await screen.findByText('This browser cannot show notifications.')).toBeInTheDocument()
})

test('an iPhone needs the site on its home screen first', async () => {
  browser()
  Object.defineProperty(navigator, 'userAgent', {
    configurable: true,
    value: 'Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X)',
  })
  open()
  expect(await screen.findByText(/add this site to your home screen/)).toBeInTheDocument()
})

test('not set up on the server: the part is not there', async () => {
  browser()
  const server = open({ [PUSH]: ok({ available: false, public_key: null, subscriptions: [] }) })
  await screen.findByRole('heading', { name: 'Display name' })
  await waitFor(() => expect(server.sent.map((s) => s.call)).toContain(PUSH))
  expect(heading()).not.toBeInTheDocument()
})

test('a guest is not offered it', async () => {
  browser()
  const server = open({ 'GET /api/auth/me': ok(GUEST) })
  await screen.findByRole('heading', { name: 'Display name' })
  expect(heading()).not.toBeInTheDocument()
  expect(server.sent.map((s) => s.call)).not.toContain(PUSH)
})

test('a subscription that is not this account’s counts as off', async () => {
  browser({ permission: 'granted', subscribed: true })
  open()
  expect(await button('Turn on for this device')).toBeInTheDocument()
})

test('turning off tells the server, then the browser', async () => {
  const { has } = browser({ permission: 'granted', subscribed: true })
  const server = open({ [PUSH]: state([listed]), [REMOVE]: ok() })
  const off = await button('Turn off for this device')
  server.routes[PUSH] = state()
  await userEvent.click(off)
  expect(await button('Turn on for this device')).toBeInTheDocument()
  expect(server.calls(REMOVE)[0].body).toEqual({ endpoint: ENDPOINT })
  expect(has()).toBe(false)
})

test('the two kinds are saved one by one', async () => {
  browser()
  const server = open({
    [PUSH]: state([listed]),
    [CHANGE]: ok({ invites: false, tournaments: true }),
  })
  const invites = await screen.findByRole('checkbox', { name: 'Game invites from friends' })
  await userEvent.click(invites)
  await waitFor(() => expect(invites).not.toBeChecked())
  expect(server.calls(CHANGE)[0].body).toEqual({ invites: false, tournaments: true })
  expect(screen.getByRole('checkbox', { name: /Tournaments I joined/ })).toBeChecked()
})

test('no worker on the page: says so', async () => {
  browser({ registered: false })
  open()
  await userEvent.click(await button('Turn on for this device'))
  expect(await screen.findByText(/not ready yet/)).toBeInTheDocument()
})

test('an address the server refuses is reported', async () => {
  browser()
  open({ [ADD]: fail(422, 'push_endpoint_refused') })
  await userEvent.click(await button('Turn on for this device'))
  expect(await screen.findByText('Notifications do not work with this browser.')).toBeInTheDocument()
})
