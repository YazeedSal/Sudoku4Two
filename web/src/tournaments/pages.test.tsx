import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { discardAll } from '../game/registry'
import { ACCOUNT, fail, GUEST, ok, SIGNED_OUT, stubServer, visit } from '../test-server'
import {
  BASE,
  emptiesOf,
  fakeTournament,
  rightAt,
  wrongAt,
  type Options,
} from '../test-tournament'
import { normaliseCode } from './code'
import { resetClock } from './serverClock'

beforeEach(() => {
  localStorage.clear()
  resetClock()
  vi.useFakeTimers({ shouldAdvanceTime: true })
})
afterEach(() => {
  discardAll()
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
const button = (name: string | RegExp) => screen.getByRole('button', { name })
const link = (name: string | RegExp) => screen.getByRole('link', { name })

function setup(path: string, options: Options = {}, routes = {}, me = ok(ACCOUNT)) {
  const fake = fakeTournament(options)
  const server = stubServer({
    'GET /api/auth/me': me,
    'GET /api/tournaments': () => ok({ items: [fake.view()] }),
    'GET /api/tournaments/by-code/ABC234': () => ok(fake.view()),
    ...fake.routes,
    ...routes,
  })
  visit(path)
  return { fake, server }
}

const cells = () => screen.getAllByRole('gridcell')
const label = (cell: number) => cells()[cell].getAttribute('aria-label')!
const enter = (cell: number, digit: number) => {
  fireEvent.click(cells()[cell])
  fireEvent.keyDown(document.body, { key: String(digit) })
}
const ready = () => screen.findByRole('grid', { name: 'Sudoku board' })
const heading = (name: RegExp) => screen.findByRole('heading', { name })

test('codes are read in any case and with spaces', () => {
  expect(normaliseCode(' abc 234 ')).toBe('ABC234')
  expect(normaliseCode('ab-c2-34')).toBe('ABC234')
  expect(normaliseCode('abc10l')).toBeNull()
})

describe('a visitor who is not signed in', () => {
  test('reads about tournaments and can enter a code, and no guest is made', async () => {
    const { server } = setup('/tournaments', {}, {}, SIGNED_OUT)
    await screen.findByRole('link', { name: 'Create an account' })
    fireEvent.change(screen.getByLabelText('Tournament code'), { target: { value: 'abc 234' } })
    fireEvent.click(button('Open'))
    await screen.findByRole('button', { name: 'Continue as a guest' })
    expect(window.location.pathname).toBe('/tournaments/join/ABC234')
    expect(server.calls()).toEqual([])
  })

  test('becomes a guest only on pressing, and joins only on a second press', async () => {
    const { server } = setup(
      '/tournaments/join/abc234',
      { joined: false, startsIn: 60_000 },
      { 'POST /api/auth/guest': ok(GUEST, 201) },
      SIGNED_OUT,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Continue as a guest' }))
    await screen.findByRole('button', { name: 'Join this tournament' })
    expect(server.calls(`POST ${BASE}/join`)).toEqual([])
    fireEvent.click(button('Join this tournament'))
    await screen.findByText('You are in.')
    expect(server.calls(`POST ${BASE}/join`)[0].body).toEqual({ join_code: 'ABC234' })
  })
})

test('a guest is sent to make an account for a public tournament, and comes back', async () => {
  setup('/tournaments/t1', { kind: 'public', joined: false }, {}, ok(GUEST))
  const sign = await screen.findByRole('link', { name: 'Create an account to join' })
  expect(sign).toHaveAttribute('href', '/sign-up?next=%2Ftournaments%2Ft1')
})

test('an unknown code says so', async () => {
  setup('/tournaments/join/ZZZ999', {}, {
    'GET /api/tournaments/by-code/ZZZ999': fail(404, 'not_found'),
  })
  expect(await screen.findByText(/Check the code/)).toBeInTheDocument()
})

test('the countdown leads into play by itself', async () => {
  setup('/tournaments/t1', { startsIn: 8_000, skew: -120_000 })
  expect(await screen.findByRole('timer')).toHaveTextContent('0:08')
  await pass(9_000)
  await ready()
  expect(window.location.pathname).toBe('/tournaments/t1/play')
})

test('the host starts early only after a question', async () => {
  const { server } = setup('/tournaments/t1', { startsIn: 600_000, host: true })
  fireEvent.click(await screen.findByRole('button', { name: 'Start now' }))
  expect(server.calls(`POST ${BASE}/start`)).toEqual([])
  fireEvent.click(button('Yes, start'))
  await waitFor(() => expect(screen.getByRole('timer')).toHaveTextContent(/0:(10|09)/))
})

test('nothing is asked while the tab is hidden', async () => {
  const hidden = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  const { server } = setup('/tournaments/t1')
  await screen.findByRole('table')
  hidden.mockReturnValue('hidden')
  act(() => void document.dispatchEvent(new Event('visibilitychange')))
  const asked = server.calls().length
  await pass(120_000)
  expect(server.calls()).toHaveLength(asked)
  hidden.mockReturnValue('visible')
  act(() => void document.dispatchEvent(new Event('visibilitychange')))
  await waitFor(() => expect(server.calls().length).toBeGreaterThan(asked))
})

test('the own row is shown below the top', async () => {
  const me = { place: 30, display_name: 'sam', solved: 1, last_solve_ms: 1000, you: true }
  setup('/tournaments/t1', {}, {
    [`GET ${BASE}/standings`]: ok({
      tournament_id: 't1',
      status: 'running',
      final: false,
      participant_count: 40,
      top: [{ ...me, place: 1, display_name: 'kim', you: false }],
      you: me,
      review_notice: null,
    }),
  })
  expect(await screen.findByText('You are 30 of 40 players, with 1 solved.')).toBeInTheDocument()
  expect(within(screen.getByRole('table')).getByText('(you)')).toBeInTheDocument()
})

describe('playing', () => {
  test('a wrong digit freezes the board with the time left', async () => {
    const { server } = setup('/tournaments/t1/play')
    await ready()
    const [a, b] = emptiesOf(1)
    enter(a, wrongAt(1, a))
    expect(await screen.findByText('Wrong digit. Wait 10 s.')).toBeInTheDocument()
    expect(button(/^Enter 1,/)).toBeDisabled()
    expect(button('Skip puzzle')).toBeDisabled()
    enter(b, rightAt(1, b))
    expect(label(b)).toContain('empty')
    await pass(10_500)
    expect(button(/^Enter 1,/)).toBeEnabled()
    enter(b, rightAt(1, b))
    await waitFor(() => expect(server.calls(`POST ${BASE}/moves`)).toHaveLength(2))
  })

  test('a solve shows the next puzzle, and undo does not reach back', async () => {
    const { fake } = setup('/tournaments/t1/play', { left: 1 })
    await ready()
    const cell = emptiesOf(1).at(-1)!
    enter(cell, rightAt(1, cell))
    await heading(/Puzzle 2/)
    expect(screen.getByText('Solved! Here is puzzle 2.')).toBeInTheDocument()
    expect(button('Undo')).toBeDisabled()
    const next = emptiesOf(2)[0]
    enter(next, rightAt(2, next))
    await waitFor(() => expect(fake.board().grid[next]).not.toBe('0'))
    fireEvent.click(button('Undo'))
    await waitFor(() => expect(label(next)).toContain('empty'))
    expect(button('Undo')).toBeDisabled()
  })

  test('skipping asks first, then says when it is possible again', async () => {
    const { server } = setup('/tournaments/t1/play')
    await ready()
    fireEvent.click(button('Skip puzzle'))
    expect(server.calls(`POST ${BASE}/skip`)).toEqual([])
    fireEvent.click(button('Keep solving'))
    fireEvent.click(button('Skip puzzle'))
    fireEvent.click(button('Yes, skip it'))
    await heading(/Puzzle 2/)
    expect(button(/possible again in 10 minutes/)).toBeDisabled()
  })

  test('time left is announced at one minute, and the end shows the result', async () => {
    setup('/tournaments/t1/play', { startsIn: -60_000, length: 122_000 })
    await ready()
    expect(screen.queryByText('1 minute left.')).not.toBeInTheDocument()
    await pass(2_500)
    expect(screen.getByText('1 minute left.')).toBeInTheDocument()
    await pass(61_000)
    expect(await heading(/Time is up/)).toHaveFocus()
    expect(screen.queryByRole('button', { name: /^Enter/ })).not.toBeInTheDocument()
    expect(await screen.findByText('2 of 3')).toBeInTheDocument()
  })

  test('opened after the end, the result is shown without a board', async () => {
    setup('/tournaments/t1/play', { startsIn: -700_000, length: 600_000 })
    expect(await heading(/Time is up/)).toBeInTheDocument()
    expect(screen.queryByRole('grid')).not.toBeInTheDocument()
  })

  test('the waiting room notices an early start', async () => {
    const { fake } = setup('/tournaments/t1/play', { startsIn: 600_000 })
    await heading(/Get ready/)
    await fake.routes[`POST ${BASE}/start`]()
    await pass(17_000)
    await ready()
  })

  test('somebody who has not joined is told so', async () => {
    setup('/tournaments/t1/play', { joined: false })
    expect(await screen.findByText('You are not in this tournament.')).toBeInTheDocument()
    expect(link('Go to the tournament')).toBeInTheDocument()
  })
})

test('hosting needs an account', async () => {
  setup('/tournaments/new', {}, {}, ok(GUEST))
  expect(await screen.findByRole('link', { name: 'Create an account' })).toHaveAttribute(
    'href',
    '/sign-up?next=%2Ftournaments%2Fnew',
  )
})

test('a tournament is made with the chosen settings', async () => {
  const { server } = setup('/tournaments/new', {}, {
    'POST /api/tournaments': () => ok(fakeTournament({ startsIn: 600_000 }).view(), 201),
  })
  fireEvent.change(await screen.findByLabelText('Name'), { target: { value: ' Lunch ' } })
  fireEvent.change(screen.getByLabelText('Length in minutes'), { target: { value: '5' } })
  fireEvent.click(button('Create'))
  expect(screen.getByText('Choose 10 to 120 minutes.')).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Length in minutes'), { target: { value: '45' } })
  fireEvent.click(button('Create'))
  await waitFor(() => expect(window.location.pathname).toBe('/tournaments/t1'))
  expect(server.calls('POST /api/tournaments')[0].body).toEqual({
    name: 'Lunch',
    difficulty: 'mix',
    length_minutes: 45,
    starts_at: null,
  })
})
