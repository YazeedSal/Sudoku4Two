import { act, fireEvent, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { GUEST, ok, SIGNED_OUT, stubServer, visit, type Reply } from '../test-server'
import { joined, FakeSocket, socket, waiting, player } from '../test-live'
import { OFFER_AFTER_MS, POLL_MS } from './QuickSearch'
import { discardAll } from './registry'

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  FakeSocket.all = []
  vi.stubGlobal('WebSocket', FakeSocket)
})
afterEach(() => {
  discardAll()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const POLL = 'POST /api/match'
const CANCEL = 'POST /api/match/cancel'
const status = (value: string, extra = {}): Reply =>
  ok({ status: value, game_id: null, elsewhere: [], ...extra })
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const later = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

async function search(routes: Parameters<typeof stubServer>[0] = {}) {
  vi.useFakeTimers()
  const server = stubServer({
    'GET /api/auth/me': ok(GUEST),
    [POLL]: status('waiting'),
    [CANCEL]: ok(),
    ...routes,
  })
  visit('/together')
  await later(0)
  click('Quick match')
  await later(0)
  return server
}

const bodies = (server: ReturnType<typeof stubServer>, call = POLL) =>
  server.calls(call).map((c) => c.body as { search_id: string; difficulty: string })

test('asking for a match makes a guest, polls, and goes to the game once matched', async () => {
  vi.useFakeTimers()
  const server = stubServer({
    'GET /api/auth/me': SIGNED_OUT,
    'POST /api/auth/guest': ok(GUEST, 201),
    [POLL]: status('waiting'),
  })
  visit('/together')
  await later(0)
  expect(server.calls()).toEqual([])
  fireEvent.click(screen.getByRole('radio', { name: /Co-op/ }))
  fireEvent.click(screen.getByRole('radio', { name: 'Hard' }))
  click('Quick match')
  await later(0)
  expect(screen.getByRole('heading', { name: 'Looking for a player' })).toBeVisible()
  expect(screen.getByText('Co-op, hard')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()
  await later(3 * POLL_MS)
  const asked = bodies(server)
  expect(asked.length).toBeGreaterThanOrEqual(3)
  expect(new Set(asked.map((b) => b.search_id)).size).toBe(1)
  expect(asked[0]).toMatchObject({ mode: 'coop', difficulty: 'hard' })
  expect(screen.getByRole('timer', { name: 'Waited' })).toHaveTextContent('0:06')

  server.routes[POLL] = status('matched', { game_id: 'g1' })
  await later(POLL_MS)
  expect(window.location.pathname).toBe('/live/g1')
  expect(FakeSocket.all).toHaveLength(1)
  // Matched: there is nothing to cancel.
  expect(server.calls(CANCEL)).toEqual([])
})

test('cancelling stops asking and says so to the server', async () => {
  const server = await search()
  click('Cancel')
  await later(10 * POLL_MS)
  expect(screen.getByRole('heading', { name: 'Play together' })).toBeVisible()
  expect(bodies(server, CANCEL)).toEqual([{ search_id: bodies(server)[0].search_id }])
  expect(server.calls(POLL)).toHaveLength(1)
})

test('going to another page cancels too, and so does closing it', async () => {
  const server = await search()
  act(() => {
    window.dispatchEvent(new Event('pagehide'))
  })
  await later(0)
  expect(server.calls(CANCEL)).toHaveLength(1)
  fireEvent.click(screen.getByRole('link', { name: /Sudoku/ }))
  await later(0)
  expect(server.calls(CANCEL).length).toBeGreaterThanOrEqual(2)
})

test('after a while another level or a solo game is offered', async () => {
  const server = await search({ [POLL]: status('waiting', { elsewhere: ['medium'] }) })
  expect(screen.queryByRole('button', { name: /instead/ })).toBeNull()
  await later(OFFER_AFTER_MS)
  expect(screen.getByRole('link', { name: 'Play easy levels alone' })).toHaveAttribute(
    'href',
    '/levels/easy',
  )
  click('Play medium instead')
  await later(0)
  expect(screen.getByText('Race, medium')).toBeVisible()
  const asked = bodies(server)
  expect(asked.at(-1)!.difficulty).toBe('medium')
  expect(asked.at(-1)!.search_id).not.toBe(asked[0].search_id)
  expect(bodies(server, CANCEL)[0]).toEqual({ search_id: asked[0].search_id })
})

test('a search taken over by another tab stops', async () => {
  const server = await search({ [POLL]: status('stopped') })
  expect(screen.getByRole('alert')).toHaveTextContent('another tab')
  await later(5 * POLL_MS)
  expect(server.calls(POLL)).toHaveLength(1)
  server.routes[POLL] = status('waiting')
  click('Search again')
  await later(0)
  expect(screen.getByRole('heading', { name: 'Looking for a player' })).toBeVisible()
  expect(server.calls(CANCEL)).toEqual([])
})

test('a lost connection is tried again, and nobody waits for ever', async () => {
  const server = await search({ [POLL]: 'offline' })
  expect(screen.getByText(/cannot reach the server/)).toBeVisible()
  server.routes[POLL] = status('waiting')
  await later(3 * POLL_MS)
  expect(screen.queryByText(/cannot reach/)).toBeNull()
  await later(5 * 60_000)
  expect(screen.getByRole('alert')).toHaveTextContent('Nobody came')
  const asked = server.calls(POLL).length
  await later(10 * POLL_MS)
  expect(server.calls(POLL)).toHaveLength(asked)
  expect(server.calls(CANCEL)).toHaveLength(1)
})

/** In a quick match, as the live page. */
async function matched() {
  const server = await search({ [POLL]: status('matched', { game_id: 'g1' }) })
  await later(0)
  act(() => {
    socket().open()
    socket().say(
      joined('race', { quick: true }),
      waiting('race', { ready_by: new Date(Date.now() + 30_000).toISOString() }),
    )
  })
  server.routes[POLL] = status('waiting')
  return server
}

test('the room of a quick match has no code, and a time to be ready', async () => {
  await matched()
  expect(screen.queryByText('Room code')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Copy link' })).toBeNull()
  expect(screen.getByRole('timer', { name: 'Seconds to be ready' })).toHaveTextContent('30')
  await later(5_000)
  expect(screen.getByRole('timer', { name: 'Seconds to be ready' })).toHaveTextContent('25')
  click('I am ready')
  expect(socket().of('ready')).toHaveLength(1)
})

test('when the other does not show up, this player searches again', async () => {
  const server = await matched()
  act(() => {
    socket().say({ type: 'match_closed', reason: 'partner_missing' })
    socket().drop(4410)
  })
  await later(0)
  expect(window.location.pathname).toBe('/together')
  expect(screen.getByText('The other player did not show up.')).toBeVisible()
  expect(bodies(server).at(-1)).toMatchObject({ mode: 'race', difficulty: 'easy' })
})

test('who was not ready is told, and chooses', async () => {
  const server = await matched()
  const before = server.calls(POLL).length
  act(() => {
    socket().say({ type: 'match_closed', reason: 'you_missing' })
    socket().drop(4410)
  })
  await later(10 * POLL_MS)
  expect(screen.getByRole('alert')).toHaveTextContent('not ready in time')
  expect(server.calls(POLL)).toHaveLength(before)
  click('Search again')
  await later(0)
  expect(screen.getByRole('heading', { name: 'Looking for a player' })).toBeVisible()
})

test('a match with the two people named works like any room', async () => {
  await matched()
  act(() => socket().say({ type: 'player_left', player_id: 'p2' }))
  const seats = screen.getByRole('list', { name: 'Players' })
  expect(within(seats).getByText('Disconnected')).toBeVisible()
  act(() =>
    socket().say({ type: 'player_reconnected', player_id: player('p2', 'Bob').player_id }),
  )
  expect(within(seats).queryByText('Disconnected')).toBeNull()
})
