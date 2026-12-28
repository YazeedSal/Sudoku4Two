import { act, fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { empties, fakeGame, right, solution, wrong } from '../test-game'
import { fail, GUEST, ok, SIGNED_OUT, stubServer, visit } from '../test-server'
import { discardAll } from './registry'
import { HIDDEN_PAUSE_MS, KEEP_ALIVE_MS } from './useSoloGame'
import { RETRY_MS } from './sync'

beforeEach(() => localStorage.clear())
afterEach(() => {
  discardAll()
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

const [a, b, c] = empties
const level = (number: number, extra: object = {}) => ({
  level_id: `L${number}`,
  difficulty: 'easy',
  number,
  completed: false,
  best_time_ms: null,
  active_game_id: null,
  ...extra,
})
const levels = (items: object[]) => ok({ items, page: 1, page_size: 100, total: items.length })
const LEVELS = 'GET /api/levels?difficulty=easy&page=1&page_size=100'

function setup(
  options: Parameters<typeof fakeGame>[0] = {},
  routes: Parameters<typeof stubServer>[0] = {},
) {
  const game = fakeGame(options)
  const server = stubServer({
    'GET /api/auth/me': ok(GUEST),
    [LEVELS]: levels([level(3, { active_game_id: 'g1' }), level(4)]),
    ...game.routes,
    ...routes,
  })
  visit('/play/g1')
  return { game, server }
}

const cells = () => screen.getAllByRole('gridcell')
const ready = () => screen.findByRole('grid', { name: 'Sudoku board' })
const press = (key: string) => fireEvent.keyDown(document.body, { key })
const enter = (cell: number, digit: number) => {
  fireEvent.click(cells()[cell])
  press(String(digit))
}
const label = (cell: number) => cells()[cell].getAttribute('aria-label')!
const said = () =>
  screen
    .getAllByRole('status')
    .map((node) => node.textContent)
    .join(' ')
const button = (name: string | RegExp) => screen.getByRole('button', { name })

/** A grid with everything filled but the last empty cell. */
const almost = [...solution].map((d, cell) => (cell === empties.at(-1) ? '0' : d)).join('')
const last = empties.at(-1)!

test('a move shows at once and reaches the server', async () => {
  const { game } = setup()
  await ready()
  enter(a, right(a))
  expect(label(a)).toContain(`, ${right(a)}`)
  await waitFor(() => expect(game.view().board.grid[a]).toBe(String(right(a))))
  expect(await screen.findByRole('heading', { name: 'Easy 3' })).toBeInTheDocument()
})

describe('mistakes shown', () => {
  test('wrong digits are marked once the server says so', async () => {
    setup()
    await ready()
    enter(a, wrong(a))
    expect(label(a)).not.toContain('wrong')
    await waitFor(() => expect(label(a)).toContain('wrong'))
    expect(said()).toContain('Wrong digit. Mistake 1 of 3.')
  })

  test('the third mistake offers to restart the level', async () => {
    const fresh = fakeGame({ gameId: 'g2' })
    const { server } = setup({}, { 'POST /api/games': ok(fresh.view(), 201), ...fresh.routes })
    await ready()
    for (const cell of [a, b, c]) enter(cell, wrong(cell))
    expect(await screen.findByRole('heading', { name: 'Three mistakes' })).toHaveFocus()
    enter(empties[5], right(empties[5]))
    expect(label(empties[5])).toContain('empty')

    await userEvent.click(button('Restart level'))
    await waitFor(() => expect(window.location.pathname).toBe('/play/g2'))
    await ready()
    expect(server.calls('POST /api/games')[0].body).toEqual({
      level_id: 'L3',
      show_mistakes: true,
    })
    // The address changes a moment before the new board is drawn.
    await waitFor(() => expect(label(a)).toContain('empty'))
  })
})

describe('mistakes hidden', () => {
  test('nothing gives a wrong digit away, and a full grid only says something is off', async () => {
    const { game } = setup({ showMistakes: false, grid: almost })
    await ready()
    expect(screen.getByText('Mistakes are hidden')).toBeInTheDocument()
    enter(last, wrong(last))
    await waitFor(() => expect(game.view().seq).toBe(1))
    await waitFor(() => expect(said()).toContain('full, but something is not right'))
    expect(label(last)).not.toContain('wrong')
    expect(said()).not.toContain('Wrong digit')
  })
})

test('finishing shows the time, a new best and the next level', async () => {
  const next = fakeGame({ gameId: 'g4' })
  const { game, server } = setup(
    { grid: almost },
    { 'POST /api/games': ok(next.view(), 201), ...next.routes },
  )
  await ready()
  await screen.findByRole('heading', { name: 'Easy 3' })
  game.pass(64_000)
  enter(last, right(last))
  expect(await screen.findByRole('heading', { name: 'Solved!' })).toHaveFocus()
  expect(screen.getByText('New best time!')).toBeInTheDocument()
  expect(screen.getByText('1:05', { selector: 'dd' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Back to easy levels' })).toBeInTheDocument()

  await userEvent.click(button('Next level'))
  await waitFor(() => expect(window.location.pathname).toBe('/play/g4'))
  expect(server.calls('POST /api/games')[0].body).toEqual({ level_id: 'L4', show_mistakes: true })
})

test('a slower time shows the best one', async () => {
  const { game } = setup(
    { grid: almost },
    { [LEVELS]: levels([level(3, { completed: true, best_time_ms: 30_000 })]) },
  )
  await ready()
  await screen.findByRole('heading', { name: 'Easy 3' })
  game.pass(64_000)
  enter(last, right(last))
  await screen.findByRole('heading', { name: 'Solved!' })
  expect(screen.queryByText('New best time!')).not.toBeInTheDocument()
  expect(screen.getByText('0:30')).toBeInTheDocument()
  // The last level has no next one.
  expect(screen.queryByRole('button', { name: 'Next level' })).not.toBeInTheDocument()
})

test('the finish screen says what was earned and celebrates a new player level', async () => {
  const { game } = setup({
    grid: almost,
    xp: {
      amount: 29,
      level_before: 1,
      level_after: 2,
      parts: [
        { kind: 'solved', xp: 20 },
        { kind: 'no_mistakes', xp: 5 },
        { kind: 'speed', xp: 4 },
      ],
    },
  })
  await ready()
  enter(last, right(last))
  await screen.findByRole('heading', { name: 'Solved!' })
  expect(screen.getByText('+29 XP')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Create an account' })).toHaveAttribute(
    'href',
    '/sign-up?next=%2Fplay%2Fg1',
  )
  expect(screen.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
    'Solving it +20',
    'No mistakes +5',
    'Quick first try +4',
  ])
  expect(screen.getByText('Level up! You reached level 2.')).toBeInTheDocument()
  expect(game.view().status).toBe('finished')
})

test('a level solved again is explained kindly, without a celebration', async () => {
  setup({
    grid: almost,
    xp: { amount: 1, level_before: 3, level_after: 3, parts: [{ kind: 'repeat', xp: 1 }] },
  })
  await ready()
  enter(last, right(last))
  await screen.findByRole('heading', { name: 'Solved!' })
  expect(screen.getByText(/had solved this one already/)).toBeInTheDocument()
  expect(screen.queryByText(/Level up/)).not.toBeInTheDocument()
})

test('pausing covers the grid, and resuming brings it back', async () => {
  const { game } = setup()
  await ready()
  await userEvent.click(button('Pause'))
  expect(screen.queryByRole('grid')).not.toBeInTheDocument()
  expect(button('Resume game')).toHaveFocus()
  expect(button(/Enter 1,/)).toBeDisabled()
  await waitFor(() => expect(game.view().paused).toBe(true))

  await userEvent.click(button('Resume game'))
  await ready()
  await waitFor(() => expect(game.view().paused).toBe(false))
})

test('a paused game opens covered', async () => {
  const game = fakeGame()
  game.pauseElsewhere()
  stubServer({ 'GET /api/auth/me': ok(GUEST), [LEVELS]: levels([level(3)]), ...game.routes })
  visit('/play/g1')
  expect(await screen.findByRole('button', { name: 'Resume game' })).toBeInTheDocument()
})

function hide(state: 'hidden' | 'visible') {
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue(state)
  act(() => void document.dispatchEvent(new Event('visibilitychange')))
}
const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

test('a tab left hidden pauses the game, a short look away does not', async () => {
  vi.useFakeTimers()
  const { game } = setup()
  await wait(0)
  hide('hidden')
  await wait(5_000)
  hide('visible')
  expect(game.view().paused).toBe(false)
  hide('hidden')
  await wait(HIDDEN_PAUSE_MS)
  expect(game.view().paused).toBe(true)
  hide('visible')
  await wait(0)
  expect(button('Resume game')).toBeInTheDocument()
})

test('the clock follows the server, which is asked now and then', async () => {
  vi.useFakeTimers()
  const { game, server } = setup()
  await wait(0)
  const clock = () => screen.getByRole('timer').textContent
  await wait(10_000)
  expect(clock()).toBe('0:10')
  game.pass(57_000)
  await wait(KEEP_ALIVE_MS - 10_000)
  expect(server.calls('GET /api/games/g1')).toHaveLength(2)
  expect(clock()).toBe('0:57')
  await wait(3_000)
  expect(clock()).toBe('1:00')
})

test('moves made without a connection are kept, said calmly, and sent later', async () => {
  vi.useFakeTimers()
  const { game, server } = setup()
  await wait(0)
  const moves = 'POST /api/games/g1/moves'
  const working = server.routes[moves]
  server.routes[moves] = 'offline'
  enter(a, right(a))
  enter(b, right(b))
  await wait(0)
  expect(said()).toContain('Your moves are kept')
  expect(label(b)).toContain(`, ${right(b)}`)
  server.routes[moves] = working
  await wait(RETRY_MS[0])
  expect(game.view().seq).toBe(2)
  expect(said()).not.toContain('Offline')
})

test('leaving the page does not lose the unsent moves', async () => {
  vi.useFakeTimers()
  const { game, server } = setup()
  await wait(0)
  const moves = 'POST /api/games/g1/moves'
  const working = server.routes[moves]
  server.routes[moves] = 'offline'
  enter(a, right(a))
  await wait(0)
  fireEvent.click(screen.getByRole('link', { name: 'Solo levels' }))
  server.routes[moves] = working
  await wait(RETRY_MS[0])
  expect(game.view().board.grid[a]).toBe(String(right(a)))
})

test('undo takes back several moves in one go', async () => {
  const { game } = setup()
  await ready()
  fireEvent.click(cells()[a])
  press('n')
  press('5')
  press('n')
  press(String(right(a)))
  await userEvent.click(button('Undo'))
  await waitFor(() => expect(game.view().board.notes[a]).toBe(16))
  expect(game.view().board.grid[a]).toBe('0')
  await userEvent.click(button('Redo'))
  await waitFor(() => expect(game.view().board.grid[a]).toBe(String(right(a))))
})

test('a game restarted elsewhere is explained', async () => {
  const { game } = setup()
  await ready()
  game.abandon()
  enter(a, right(a))
  expect(
    await screen.findByRole('heading', { name: 'This attempt is closed' }),
  ).toBeInTheDocument()
})

test('a game that is not yours is not found', async () => {
  stubServer({ 'GET /api/auth/me': ok(GUEST), 'GET /api/games/g1': fail(404, 'not_found') })
  visit('/play/g1')
  expect(await screen.findByRole('heading', { name: 'Game not found' })).toBeInTheDocument()
})

test('an unreachable server can be tried again', async () => {
  const game = fakeGame()
  const server = stubServer({
    'GET /api/auth/me': ok(GUEST),
    [LEVELS]: levels([level(3)]),
    'GET /api/games/g1': 'offline',
  })
  visit('/play/g1')
  expect(await screen.findByRole('alert')).toHaveTextContent('cannot reach the server')
  Object.assign(server.routes, game.routes)
  await userEvent.click(button('Try again'))
  await ready()
})

test('a session that ends during a game asks to sign in, and no guest is made', async () => {
  const { server } = setup()
  await ready()
  server.routes['POST /api/games/g1/moves'] = SIGNED_OUT
  enter(a, right(a))
  expect(await screen.findByRole('heading', { name: 'You were signed out' })).toBeInTheDocument()
  expect(server.calls('POST /api/auth/guest')).toHaveLength(0)
})

test('the home page offers to continue the unfinished game', async () => {
  setup()
  await ready()
  await screen.findByRole('heading', { name: 'Easy 3' })
  await userEvent.click(screen.getByRole('link', { name: /Sudoku/ }))
  await userEvent.click(screen.getByRole('link', { name: 'Continue easy level 3' }))
  await ready()
  expect(window.location.pathname).toBe('/play/g1')
})
