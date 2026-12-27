import { act, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import source from '../../sw/sw.js?raw'
import { beforeAll, expect, test, vi } from 'vitest'
import { GUEST, ok, stubServer, visit } from '../test-server'
import { listenForInstall } from './install'

beforeAll(() => listenForInstall())

function offerInstall(outcome: 'accepted' | 'dismissed') {
  const prompt = vi.fn(async () => {})
  const event = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), {
    prompt,
    userChoice: Promise.resolve({ outcome }),
  })
  act(() => void window.dispatchEvent(event))
  return { event, prompt }
}

test('offers to install only when the browser does, and not again once dismissed', async () => {
  stubServer({ 'GET /api/auth/me': ok(GUEST) })
  const page = visit('/')
  expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
  const { event } = offerInstall('accepted')
  expect(event.defaultPrevented).toBe(true)
  await userEvent.click(screen.getByRole('button', { name: 'No thanks' }))
  expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
  offerInstall('accepted')
  page.unmount()
  visit('/')
  expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
})

test('opens the browser’s dialog', async () => {
  stubServer({ 'GET /api/auth/me': ok(GUEST) })
  visit('/')
  const { prompt } = offerInstall('accepted')
  await userEvent.click(screen.getByRole('button', { name: 'Install' }))
  expect(prompt).toHaveBeenCalled()
})

/** sw/sw.js run against stand-ins, to see which requests it answers. */
function worker() {
  const handlers: Record<string, (event: unknown) => void> = {}
  const self = {
    addEventListener: (name: string, handle: (event: unknown) => void) => {
      handlers[name] = handle
    },
    location: { origin: 'https://s4t.test' },
  }
  const cache = { match: async () => new Response('kept') }
  const caches = { open: async () => cache, match: cache.match }
  // The build bundles its one import; here that is a stand-in.
  const script = source.replace(/^import \{ installPush \}.*$/m, '')
  const installPush = vi.fn()
  new Function('self', 'caches', 'VERSION', 'FILES', 'installPush', script)(
    self,
    caches,
    '1',
    [],
    installPush,
  )
  expect(installPush).toHaveBeenCalledWith(self)
  return (url: string, init: { method?: string; mode?: string } = {}) => {
    const respondWith = vi.fn()
    const request = { url, method: 'GET', mode: 'cors', ...init }
    handlers.fetch({ request, respondWith })
    return respondWith.mock.calls.length > 0
  }
}

test('the service worker leaves the API and everything that changes something alone', () => {
  const answers = worker()
  expect(answers('https://s4t.test/assets/app.js')).toBe(true)
  expect(answers('https://s4t.test/profile', { mode: 'navigate' })).toBe(true)
  expect(answers('https://s4t.test/api/auth/me')).toBe(false)
  expect(answers('https://s4t.test/api/levels?difficulty=easy')).toBe(false)
  expect(answers('https://s4t.test/api/games', { method: 'POST' })).toBe(false)
  expect(answers('https://s4t.test/assets/app.js', { method: 'POST' })).toBe(false)
  expect(answers('https://elsewhere.test/a.js')).toBe(false)
})
