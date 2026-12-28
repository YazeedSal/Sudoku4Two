import { act, fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { PlayerResult } from '../contract/live'
import { fail, GUEST, ok, SIGNED_OUT, stubServer, visit } from '../test-server'
import { empties, right, wrong } from '../test-game'
import {
  accepted,
  BOTH,
  FakeSocket,
  joined,
  player,
  socket,
  state,
  waiting,
} from '../test-live'
import { discardAll } from './registry'
import { rememberSeat } from './seats'

const [a, b] = empties

beforeEach(() => {
  localStorage.clear()
  FakeSocket.all = []
  vi.stubGlobal('WebSocket', FakeSocket)
})
afterEach(() => {
  discardAll()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const guests = 'POST /api/auth/guest'
const room = (extra = {}) => ({
  game_id: 'g1',
  join_code: 'ABC234',
  mode: 'race',
  difficulty: 'hard',
  status: 'waiting',
  player_count: 1,
  ...extra,
})
const LOOKUP = 'GET /api/rooms/ABC234'
const button = (name: string | RegExp) => screen.findByRole('button', { name })
const events = () => screen.getByRole('status', { name: 'Game events' })
const say = (...messages: Parameters<FakeSocket['say']>) => act(() => socket().say(...messages))
const cells = () => screen.getAllByRole('gridcell')
const press = (cell: number, digit: number) => {
  fireEvent.click(cells()[cell])
  fireEvent.keyDown(document.body, { key: String(digit) })
}

/** The live page of a game this browser is in, with the server's first answer given. */
async function open(...messages: Parameters<FakeSocket['say']>) {
  const server = stubServer({ 'GET /api/auth/me': ok(GUEST) })
  rememberSeat(GUEST.user_id, 'g1')
  visit('/live/g1')
  await waitFor(() => expect(FakeSocket.all).toHaveLength(1))
  act(() => socket().open())
  say(...messages)
  return server
}

test('creating a room makes a guest, only then, and connects', async () => {
  const server = stubServer({
    'GET /api/auth/me': SIGNED_OUT,
    [guests]: ok(GUEST, 201),
    'POST /api/rooms': ok(room({ mode: 'coop' }), 201),
  })
  visit('/together')
  await screen.findByRole('heading', { name: 'Play together' })
  expect(server.calls()).toEqual([])
  await userEvent.click(screen.getByRole('radio', { name: /Co-op/ }))
  await userEvent.click(screen.getByRole('radio', { name: 'Hard' }))
  await userEvent.click(await button('Create room'))
  await waitFor(() => expect(window.location.pathname).toBe('/live/g1'))
  expect(server.calls('POST /api/rooms')[0].body).toEqual({ mode: 'coop', difficulty: 'hard' })
  expect(server.calls(guests)).toHaveLength(1)
  await waitFor(() => expect(FakeSocket.all).toHaveLength(1))
  expect(socket().url).toBe(`ws://${window.location.host}/api/live/g1`)
})

test('a code may be typed in lower case with spaces', async () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/together')
  const field = screen.getByLabelText('Room code')
  await userEvent.type(field, 'abc 10{Enter}')
  expect(screen.getByRole('alert')).toHaveTextContent('never contain')
  await userEvent.clear(field)
  await userEvent.type(field, ' abc 234 {Enter}')
  expect(window.location.pathname).toBe('/join/ABC234')
})

test('opening an invite takes no seat and makes no guest; joining does both', async () => {
  const server = stubServer({
    'GET /api/auth/me': SIGNED_OUT,
    [guests]: ok(GUEST, 201),
    [LOOKUP]: ok(room()),
  })
  visit('/join/ABC234')
  await button('Join game')
  expect(server.calls()).toEqual([])
  expect(FakeSocket.all).toHaveLength(0)
  await userEvent.click(await button('Join game'))
  await waitFor(() => expect(window.location.pathname).toBe('/live/g1'))
  await waitFor(() => expect(FakeSocket.all).toHaveLength(1))
})

test('a signed-in visitor sees what the invite is for, without connecting', async () => {
  stubServer({ 'GET /api/auth/me': ok(GUEST), [LOOKUP]: ok(room()) })
  visit('/join/abc234')
  expect(await screen.findByRole('heading', { name: 'Race, hard' })).toBeInTheDocument()
  expect(FakeSocket.all).toHaveLength(0)
})

test.each([
  [ok(room({ player_count: 2 })), 'This room is full'],
  [ok(room({ status: 'active' })), 'This game has started'],
  [fail(404, 'not_found'), 'No such room'],
])('an invite that cannot be used says why', async (reply, title) => {
  stubServer({ 'GET /api/auth/me': ok(GUEST), [LOOKUP]: reply })
  visit('/join/ABC234')
  expect(await screen.findByRole('heading', { name: title })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Join game' })).not.toBeInTheDocument()
})

test('the address of a game alone takes no seat', async () => {
  stubServer({ 'GET /api/auth/me': ok(GUEST) })
  visit('/live/g1')
  await button('Join game')
  expect(FakeSocket.all).toHaveLength(0)
})

test('the waiting room: code, link, seats, ready and the countdown', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  const user = userEvent.setup()
  vi.spyOn(navigator.clipboard, 'writeText').mockImplementation(writeText)
  await open(joined('race', { players: [player('p1', 'Ann')] }), waiting('race', { players: [player('p1', 'Ann')] }))
  expect(screen.getByText('ABC234')).toBeInTheDocument()
  expect(screen.getByText('Waiting for a friend')).toBeInTheDocument()
  await user.click(await button('Copy link'))
  expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/join/ABC234`)

  say({ type: 'player_joined', player: player('p2', 'Bob') })
  expect(events()).toHaveTextContent('Bob joined.')
  await user.click(await button('I am ready'))
  expect(socket().of('ready')).toEqual([{ type: 'ready', ready: true }])
  say({
    type: 'countdown',
    server_time: new Date().toISOString(),
    starts_at: new Date(Date.now() + 4_000).toISOString(),
  })
  expect(await button('Stop the countdown')).toBeInTheDocument()
  say(state('race'))
  expect(screen.getByRole('grid')).toBeInTheDocument()
  expect(events()).toHaveTextContent('Go!')
})

test('leaving the room tells the server and goes back', async () => {
  await open(joined('race'), waiting('race'))
  await userEvent.click(await button('Leave room'))
  expect(socket().of('leave')).toHaveLength(1)
  act(() => socket().drop(1000))
  await waitFor(() => expect(window.location.pathname).toBe('/together'))
})

test('a race shows both, the freeze, and asks before giving up', async () => {
  await open(joined('race'), state('race'))
  say({ type: 'opponent_progress', player_id: 'p2', filled_cells: 4, mistakes: 1 })
  expect(screen.getByRole('progressbar', { name: 'Bob: cells filled' })).toHaveAttribute(
    'aria-valuenow',
    '4',
  )
  press(a, wrong(a))
  const move = socket().of('move')[0]
  say(
    accepted(1, a, wrong(a), 1, {
      player_id: 'p1',
      move_id: move.move_id,
      mistakes: 1,
      locked_until: new Date(Date.now() + 10_000).toISOString(),
    }),
  )
  expect(screen.getByText('seconds until you can play')).toBeInTheDocument()
  expect(events()).toHaveTextContent('frozen for 10 seconds')
  expect(screen.getByRole('button', { name: /Enter 1/ })).toBeDisabled()
  press(b, right(b))
  expect(socket().of('move')).toHaveLength(1)

  say({ type: 'player_left', player_id: 'p2' })
  expect(screen.getByText(/Bob is disconnected, and loses after 2 minutes/)).toBeInTheDocument()

  await userEvent.click(await button('Give up'))
  expect(socket().of('give_up')).toHaveLength(0)
  await userEvent.click(await button('Yes, give up'))
  expect(socket().of('give_up')).toHaveLength(1)
})

const results = (mine: PlayerResult['outcome'], theirs: PlayerResult['outcome']) =>
  [mine, theirs].map((outcome, i) => ({
    player_id: BOTH[i].player_id,
    outcome,
    duration_ms: outcome === 'won' || outcome === 'solved' ? 75_000 : null,
    filled_cells: 40,
    mistakes: i,
  }))

test('the result and the rematch, which both go to', async () => {
  await open(joined('race'), state('race'))
  say({ type: 'finished', status: 'finished', results: results('won', 'gave_up'), xp: null })
  expect(screen.getByRole('heading', { name: 'You won! Bob gave up.' })).toHaveFocus()
  expect(screen.getByRole('cell', { name: '1:15' })).toBeInTheDocument()
  say({ type: 'rematch_requested', player_id: 'p2' })
  await userEvent.click(await button('Accept rematch'))
  say({ type: 'rematch_ready', game_id: 'g2', join_code: 'XYZ234' })
  await waitFor(() => expect(window.location.pathname).toBe('/live/g2'))
  await waitFor(() => expect(FakeSocket.all).toHaveLength(2))
  expect(socket().url).toContain('/api/live/g2')
})

test('co-op: the partner is told apart, and solved together', async () => {
  await open(joined('coop'), state('coop'))
  say(accepted(1, a, right(a), 1), { type: 'partner_cursor', player_id: 'p2', cell: b })
  expect(cells()[a]).toHaveAccessibleName(/entered by partner/)
  expect(cells()[a]).toHaveClass('cell-by-partner')
  expect(cells()[b]).toHaveAccessibleName(/partner is here/)
  say({ type: 'finished', status: 'finished', results: results('solved', 'solved'), xp: null })
  expect(screen.getByRole('heading', { name: 'Solved together!' })).toBeInTheDocument()
})

test('co-op: leaving keeps a way back', async () => {
  await open(joined('coop'), state('coop'))
  await userEvent.click(await button('Leave'))
  await userEvent.click(await button('Yes, leave'))
  act(() => socket().drop(1000))
  await userEvent.click(await button('Join again'))
  expect(FakeSocket.all).toHaveLength(2)
})

test('a replaced tab offers to take the game back, and does not by itself', async () => {
  await open(joined('coop'), state('coop'))
  act(() => socket().drop(4409))
  expect(screen.getByRole('heading', { name: 'Playing somewhere else' })).toBeInTheDocument()
  act(() => void window.dispatchEvent(new Event('online')))
  expect(FakeSocket.all).toHaveLength(1)
  await userEvent.click(await button('Play here instead'))
  expect(FakeSocket.all).toHaveLength(2)
})

test('a session that ended leads to signing in', async () => {
  const server = await open(joined('coop'), state('coop'))
  server.routes['GET /api/auth/me'] = SIGNED_OUT
  act(() => socket().drop(4401))
  expect(await screen.findByText(/A game can only be opened by its players/)).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('You were signed out')
})

test('looking at another page keeps the seat, says so, and gives up nothing', async () => {
  await open(joined('race'), state('race'))
  await userEvent.click(screen.getByRole('link', { name: /together/ }))
  expect(await screen.findByText(/Your race is still going/)).toBeInTheDocument()
  expect(socket().closed).toBe(false)
  expect(socket().of('leave')).toHaveLength(0)
  expect(socket().of('give_up')).toHaveLength(0)
  await userEvent.click(screen.getByRole('link', { name: 'Back to it' }))
  expect(await screen.findByRole('grid')).toBeInTheDocument()
  expect(FakeSocket.all).toHaveLength(1)
})

test('leaving the waiting room page is not being ready', async () => {
  await open(joined('race'), waiting('race'))
  await userEvent.click(await button('I am ready'))
  await userEvent.click(screen.getByRole('link', { name: 'Solo levels' }))
  await waitFor(() =>
    expect(socket().of('ready')).toEqual([
      { type: 'ready', ready: true },
      { type: 'ready', ready: false },
    ]),
  )
})

test('a second game does not break the first', async () => {
  await open(joined('race'), state('race'))
  rememberSeat(GUEST.user_id, 'g2')
  act(() => {
    window.history.pushState(null, '', '/live/g2')
    window.dispatchEvent(new PopStateEvent('popstate'))
  })
  await waitFor(() => expect(FakeSocket.all).toHaveLength(2))
  expect(FakeSocket.all[0].closed).toBe(false)
  act(() => socket().open())
  say(joined('coop', { game_id: 'g2' }), state('coop'))
  expect(screen.getByText(/Your race is still going/)).toBeInTheDocument()
})

const gain = {
  amount: 30,
  parts: [
    { kind: 'repeat' as const, xp: 5 },
    { kind: 'won' as const, xp: 25 },
  ],
  level_before: 1,
  level_after: 2,
}

test('the XP the server counted is shown, also after a reload', async () => {
  await open(
    joined('race'),
    state('race', { status: 'finished', results: results('won', 'lost'), xp: gain }),
  )
  expect(screen.getByText('+30 XP')).toBeInTheDocument()
  expect(screen.getByText(/Winning the race/)).toBeInTheDocument()
  expect(screen.getByText(/solved this puzzle before/)).toBeInTheDocument()
  expect(screen.getByText(/You reached level 2/)).toBeInTheDocument()
})

test('XP arrives with the end', async () => {
  await open(joined('race'), state('race'))
  say({ type: 'finished', status: 'finished', results: results('won', 'lost'), xp: gain })
  expect(screen.getByText('+30 XP')).toBeInTheDocument()
})

test('nothing is said when nothing was earned', async () => {
  await open(joined('race'), state('race'))
  say({ type: 'finished', status: 'finished', results: results('gave_up', 'won'), xp: null })
  expect(screen.queryByText(/XP/)).not.toBeInTheDocument()
})
