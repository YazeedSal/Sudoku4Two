import { act, screen, within } from '@testing-library/react'
import { fireEvent } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { discardAll } from '../live/registry'
import { knowsSeat } from '../live/seats'
import { FakeSocket } from '../test-live'
import { ACCOUNT, fail, GUEST, ok, SIGNED_OUT, stubServer, visit } from '../test-server'
import { invite, overview } from '../test-social'
import { MAX_POLL_MS, POLL_MS } from './SocialProvider'

const POLL = 'GET /api/social'
let visibility: DocumentVisibilityState = 'visible'

beforeEach(() => {
  sessionStorage.clear()
  localStorage.clear()
  // The room's page connects after joining.
  vi.stubGlobal('WebSocket', FakeSocket)
  visibility = 'visible'
  Object.defineProperty(document, 'visibilityState', {
    configurable: true,
    get: () => visibility,
  })
  vi.useFakeTimers()
})

afterEach(() => {
  discardAll()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const wait = (ms = 0) => act(() => vi.advanceTimersByTimeAsync(ms))

async function show(tab: DocumentVisibilityState) {
  visibility = tab
  document.dispatchEvent(new Event('visibilitychange'))
  await wait()
}

const account = (answer = ok(overview())) =>
  stubServer({ 'GET /api/auth/me': ok(ACCOUNT), [POLL]: answer })

const announced = () =>
  screen.getAllByRole('status').find((e) => e.parentElement?.classList.contains('site'))?.textContent

test('asks once, then every 25 seconds', async () => {
  const server = account()
  visit('/')
  await wait()
  expect(server.calls(POLL)).toHaveLength(1)
  await wait(POLL_MS - 1)
  expect(server.calls(POLL)).toHaveLength(1)
  await wait(1)
  expect(server.calls(POLL)).toHaveLength(2)
  await wait(POLL_MS * 3)
  expect(server.calls(POLL)).toHaveLength(5)
})

test.each([
  ['a visitor', SIGNED_OUT],
  ['a guest', ok(GUEST)],
])('asks nothing for %s', async (_, me) => {
  const server = stubServer({ 'GET /api/auth/me': me })
  visit('/practice')
  await wait(POLL_MS * 4)
  expect(server.calls(POLL)).toHaveLength(0)
  expect(server.calls()).toEqual([])
})

test('a hidden tab is quiet and asks as soon as it is shown again', async () => {
  const server = account()
  visit('/')
  await wait()
  await show('hidden')
  await wait(POLL_MS * 10)
  expect(server.calls(POLL)).toHaveLength(1)
  await show('visible')
  expect(server.calls(POLL)).toHaveLength(2)
  await wait(POLL_MS)
  expect(server.calls(POLL)).toHaveLength(3)
})

test('a tab opened in the background waits until it is shown', async () => {
  visibility = 'hidden'
  const server = account()
  visit('/')
  await wait(POLL_MS * 2)
  expect(server.calls(POLL)).toHaveLength(0)
  await show('visible')
  expect(server.calls(POLL)).toHaveLength(1)
})

test('waits longer after each error, to a limit, and returns to normal', async () => {
  const server = account()
  server.routes[POLL] = 'offline'
  visit('/')
  await wait()
  const count = () => server.calls(POLL).length
  for (const [delay, total] of [
    [POLL_MS * 2, 2],
    [POLL_MS * 4, 3],
    [MAX_POLL_MS, 4],
    [MAX_POLL_MS, 5],
  ]) {
    await wait(delay - 1)
    expect(count()).toBe(total - 1)
    await wait(1)
    expect(count()).toBe(total)
  }
  server.routes[POLL] = ok(overview())
  await wait(MAX_POLL_MS)
  expect(count()).toBe(6)
  await wait(POLL_MS)
  expect(count()).toBe(7)
})

test('obeys Retry-After', async () => {
  const server = account(fail(429, 'rate_limited', [], { 'Retry-After': '120' }))
  visit('/')
  await wait()
  await wait(119_999)
  expect(server.calls(POLL)).toHaveLength(1)
  await wait(1)
  expect(server.calls(POLL)).toHaveLength(2)
})

test('stops when the session has ended', async () => {
  const server = account()
  visit('/')
  await wait()
  server.routes[POLL] = SIGNED_OUT
  server.routes['GET /api/auth/me'] = SIGNED_OUT
  await wait(POLL_MS)
  await wait(MAX_POLL_MS * 3)
  expect(server.calls(POLL)).toHaveLength(2)
})

test('stops on sign-out', async () => {
  const server = account()
  server.routes['POST /api/auth/sign-out'] = ok()
  visit('/account')
  await wait()
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  await wait(MAX_POLL_MS * 2)
  expect(server.calls(POLL)).toHaveLength(1)
})

test('announces an invite once, also after a reload', async () => {
  account(ok(overview({ invites: [invite('i1')] })))
  const page = visit('/')
  await wait()
  expect(announced()).toBe('Sam invites you to a race, medium.')
  const notice = screen.getByRole('region', { name: 'Invitation' })
  expect(within(notice).getByRole('button', { name: 'Join' })).toBeVisible()
  expect(document.body).toHaveFocus()

  page.unmount()
  visit('/')
  await wait()
  expect(screen.getByRole('region', { name: 'Invitation' })).toBeVisible()
  expect(announced()).toBe('')
})

test('“Not now” removes the invite and it stays away', async () => {
  const server = account(ok(overview({ invites: [invite('i1')] })))
  server.routes['POST /api/social/invites/i1/dismiss'] = ok()
  visit('/')
  await wait()
  fireEvent.click(screen.getByRole('button', { name: 'Not now' }))
  await wait()
  // Even if an answer still lists it.
  await wait(POLL_MS)
  expect(screen.queryByRole('region', { name: 'Invitation' })).not.toBeInTheDocument()
  expect(announced()).toBe('')
})

test('“Join” goes to the live game', async () => {
  const server = account(ok(overview({ invites: [invite('i1')] })))
  server.routes['POST /api/social/invites/i1/accept'] = ok({
    game_id: 'g7',
    join_code: 'ABC234',
    mode: 'race',
    difficulty: 'medium',
  })
  visit('/')
  await wait()
  fireEvent.click(screen.getByRole('button', { name: 'Join' }))
  await wait()
  expect(window.location.pathname).toBe('/live/g7')
  // Accepting was the choice to join: no second question.
  expect(screen.queryByRole('heading', { name: 'Join this game?' })).not.toBeInTheDocument()
  expect(knowsSeat(ACCOUNT.user_id, 'g7')).toBe(true)
  expect(screen.queryByRole('region', { name: 'Invitation' })).not.toBeInTheDocument()
})

test('an invite that is over is explained and goes away', async () => {
  const server = account(ok(overview({ invites: [invite('i1')] })))
  server.routes['POST /api/social/invites/i1/accept'] = fail(404, 'not_found')
  visit('/')
  await wait()
  server.routes[POLL] = () => new Promise(() => {})
  fireEvent.click(screen.getByRole('button', { name: 'Join' }))
  await wait()
  expect(screen.getByRole('alert', { name: '' })).toHaveTextContent('This invite is over.')
  expect(window.location.pathname).toBe('/')
})

test('on a page with a board the invite waits in the header', async () => {
  account(ok(overview({ invites: [invite('i1')] })))
  visit('/practice')
  await wait()
  expect(screen.queryByRole('region', { name: 'Invitation' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument()
  const chip = within(screen.getByRole('banner')).getByRole('button', { name: 'Invite, 1 new' })
  expect(document.body).toHaveFocus()
  expect(announced()).toBe('Sam invites you to a race, medium.')
  fireEvent.click(chip)
  expect(screen.getByRole('button', { name: 'Join' })).toBeVisible()
  fireEvent.keyDown(chip, { key: 'Escape' })
  expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument()
  expect(chip).toHaveFocus()
})
