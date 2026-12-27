import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { PROBE_MS } from '../net/ConnectionProvider'
import { ACCOUNT, GUEST, ok, stubServer, visit } from '../test-server'
import { emptyDevice, empties, offlineLevel, solution } from './fixtures'
import { addLevels, listResults } from './store'

const ME = 'GET /api/auth/me'
const DOWNLOAD = 'POST /api/offline/levels'
const SEND = 'POST /api/offline/results'
const XP = {
  amount: 20,
  parts: [{ kind: 'solved', xp: 20 }],
  level_before: 1,
  level_after: 1,
}

beforeEach(() => emptyDevice(GUEST.user_id, ACCOUNT.user_id))
afterEach(() => vi.useRealTimers())

/** Signed in once, so that the device knows who plays here. */
async function playedHereBefore() {
  stubServer({ [ME]: ok(ACCOUNT) })
  const page = visit('/account')
  await screen.findByText(ACCOUNT.email!)
  page.unmount()
}

test('downloading makes a guest and lists the levels, which can be removed', async () => {
  const server = stubServer({
    [ME]: { status: 401, body: { error: { code: 'unauthorized', message: '', fields: [] } } },
    'POST /api/auth/guest': ok(GUEST, 201),
    [DOWNLOAD]: ok({ levels: [offlineLevel(1), offlineLevel(2)] }),
  })
  visit('/offline')
  expect(screen.getByText(/base XP only/)).toBeInTheDocument()
  await userEvent.click(await screen.findByRole('button', { name: 'Download' }))
  expect(await screen.findByText('2 levels are ready to play.')).toBeInTheDocument()
  expect(server.calls(DOWNLOAD)[0].body).toEqual({ difficulty: 'easy', count: 10, exclude: [] })
  expect(screen.getByRole('link', { name: /Level 1.*Ready/ })).toHaveAttribute(
    'href',
    '/offline/play/L1',
  )

  await userEvent.click(screen.getByRole('button', { name: 'Remove Easy level 1' }))
  await waitFor(() => expect(screen.queryByRole('link', { name: /Level 1/ })).toBeNull())
  await userEvent.click(screen.getByRole('button', { name: 'Download' }))
  // What is here already is left out.
  await waitFor(() => expect(server.calls(DOWNLOAD)).toHaveLength(2))
  expect(server.calls(DOWNLOAD)[1].body).toMatchObject({ exclude: ['L2'] })
})

test('opened without a connection, a level is played to the end and sent later', async () => {
  await addLevels(ACCOUNT.user_id, [offlineLevel(1), offlineLevel(2)])
  await playedHereBefore()
  const server = stubServer({ [ME]: 'offline' })
  visit('/offline/play/L1')
  // Who is playing is still known.
  expect(await screen.findByRole('link', { name: 'sam' })).toBeInTheDocument()
  const board = await screen.findByRole('grid')
  expect(screen.getByRole('heading', { name: 'Easy 1' })).toBeInTheDocument()
  expect(screen.getByText('No hints offline.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Hint' })).not.toBeInTheDocument()

  const cells = within(board).getAllByRole('gridcell')
  for (const cell of empties) {
    fireEvent.click(cells[cell])
    fireEvent.keyDown(cells[cell], { key: solution[cell] })
  }
  const solved = await screen.findByRole('heading', { name: 'Solved!' }, { timeout: 5000 })
  expect(solved).toBeInTheDocument()
  expect(screen.getByText(/Saved on this device/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Next level' })).toBeInTheDocument()
  expect(await listResults()).toHaveLength(1)
  expect(server.calls(SEND)).toEqual([])

  // Real timers: faked ones end fake-indexeddb's transactions too early.
  server.routes[ME] = ok(ACCOUNT)
  server.routes['GET /api/health'] = ok({ status: 'ok' })
  server.routes[SEND] = ok({ result_id: 'r', game_id: 'g', xp: XP })
  window.dispatchEvent(new Event('online'))
  expect(await screen.findByText('+20 XP', {}, { timeout: 5000 })).toBeInTheDocument()
  expect(await listResults()).toEqual([])
  expect(server.calls(SEND)).toHaveLength(1)
  // Over fifty moves are played here: slow on a busy machine.
}, 30_000)

test('a page that needs the server says so, and comes back by itself', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const server = stubServer({ [ME]: 'offline' })
  visit('/leaderboard')
  expect(await screen.findByRole('heading', { name: 'You are offline' })).toBeInTheDocument()
  server.routes[ME] = ok(GUEST)
  server.routes['GET /api/health'] = ok({ status: 'ok' })
  server.routes['GET /api/leaderboard?period=week&scope=everyone'] = 'offline'
  await vi.advanceTimersByTimeAsync(PROBE_MS)
  await waitFor(() =>
    expect(screen.queryByRole('heading', { name: 'You are offline' })).not.toBeInTheDocument(),
  )
})

test('a guest is warned that waiting results would be left behind', async () => {
  await addLevels(GUEST.user_id, [offlineLevel(1)])
  const { updateLevel } = await import('./store')
  await updateLevel(GUEST.user_id, 'L1', () => ({
    resultId: '00000000-0000-4000-8000-000000000001',
    userId: GUEST.user_id,
    owner: GUEST,
    ticket: 'ticket-1',
    levelId: 'L1',
    difficulty: 'easy',
    number: 1,
    grid: solution,
    solvedAt: 1,
    refused: null,
  }))
  stubServer({ [ME]: ok(GUEST), [SEND]: 'offline' })
  visit('/sign-in')
  expect(await screen.findByText(/1 offline result is not sent yet/)).toBeInTheDocument()
})
