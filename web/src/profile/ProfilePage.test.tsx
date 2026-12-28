import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { HistoryGame, PlayerStats } from '../contract/rest'
import { ACCOUNT, GUEST, ok, SIGNED_OUT, stubServer, visit } from '../test-server'

afterEach(() => vi.unstubAllGlobals())

const STATS = 'GET /api/me/stats'
const GAMES = 'GET /api/me/games?page=1&page_size=20'

const stats = (more: Partial<PlayerStats> = {}): PlayerStats => ({
  xp: 0,
  level: 1,
  level_xp: 0,
  level_xp_needed: 50,
  current_streak: 0,
  longest_streak: 0,
  difficulties: (['easy', 'medium', 'hard', 'expert'] as const).map((difficulty) => ({
    difficulty,
    finished: 0,
    levels_completed: 0,
    best_time_ms: null,
    average_time_ms: null,
  })) as PlayerStats['difficulties'],
  games_finished: 0,
  games_failed: 0,
  games_abandoned: 0,
  play_time_ms: 0,
  races_won: 0,
  races_lost: 0,
  coop_solved: 0,
  ...more,
})

const game = (more: Partial<HistoryGame>): HistoryGame => ({
  game_id: 'g1',
  kind: 'solo',
  level_id: 'l1',
  number: 3,
  difficulty: 'easy',
  status: 'finished',
  outcome: null,
  elapsed_ms: 65_000,
  offline: false,
  ended_at: '2026-12-20T12:00:00Z',
  xp: 29,
  ...more,
})

const page = (items: HistoryGame[], total = items.length, number = 1) =>
  ok({ items, total, page: number, page_size: 20 })

test('a visitor gets an explanation and no guest', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/profile')
  expect(await screen.findByText(/appear here once you have played/)).toBeInTheDocument()
  expect(server.calls()).toEqual([])
})

test('a new guest sees an empty profile and a nudge', async () => {
  stubServer({ 'GET /api/auth/me': ok(GUEST), [STATS]: ok(stats()), [GAMES]: page([]) })
  visit('/profile')
  expect(await screen.findByText(/Nothing here yet/)).toBeInTheDocument()
  expect(await screen.findByText('No finished games yet.')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Create an account' })).toHaveAttribute(
    'href',
    '/sign-up?next=%2Fprofile',
  )
  expect(screen.getByRole('link', { name: 'Account settings' })).toHaveAttribute('href', '/account')
})

test('shows level, streak, difficulties, games with others and history', async () => {
  const difficulties = stats().difficulties
  difficulties[0] = {
    difficulty: 'easy',
    finished: 4,
    levels_completed: 3,
    best_time_ms: 65_000,
    average_time_ms: 90_000,
  }
  stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    [STATS]: ok(
      stats({
        xp: 120,
        level: 2,
        level_xp: 70,
        level_xp_needed: 75,
        current_streak: 1,
        longest_streak: 4,
        difficulties,
        games_finished: 4,
        races_won: 2,
        races_lost: 1,
        coop_solved: 5,
      }),
    ),
    [GAMES]: page([
      game({}),
      game({ game_id: 'g2', kind: 'race', level_id: null, number: null, outcome: 'lost', xp: 14 }),
      game({
        game_id: 'g3',
        kind: 'coop',
        level_id: null,
        number: null,
        status: 'abandoned',
        outcome: 'gave_up',
        xp: null,
      }),
    ]),
  })
  visit('/profile')
  expect(await screen.findByRole('heading', { name: 'Level 2' })).toBeInTheDocument()
  expect(screen.getByText('70 of 75 XP to level 3')).toBeInTheDocument()
  expect(screen.getByRole('progressbar')).toHaveAttribute('value', '70')
  expect(screen.getByText('1 day')).toBeInTheDocument()
  expect(screen.getByText('4 days')).toBeInTheDocument()
  expect(screen.getByRole('row', { name: 'Easy 4 3 1:05 1:30' })).toBeInTheDocument()
  expect(screen.getByRole('row', { name: /Medium 0 0 .*none .*none/ })).toBeInTheDocument()
  const history = within(await screen.findByRole('region', { name: 'Past games' }))
  const rows = history.getAllByRole('listitem').map((row) => row.textContent)
  expect(rows[0]).toBe('Solo, easy, level 3SolvedDec 20, 2026, 1:05+29 XP')
  expect(rows[1]).toBe('Race, easyLostDec 20, 2026, 1:05+14 XP')
  expect(rows[2]).toBe('Co-op, easyGave upDec 20, 2026, 1:05No XP')
})

test('the history is paged', async () => {
  const server = stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    [STATS]: ok(stats()),
    [GAMES]: page([game({})], 21),
    'GET /api/me/games?page=2&page_size=20': page([game({ game_id: 'g2', number: 9 })], 21, 2),
  })
  visit('/profile')
  await userEvent.click(await screen.findByRole('link', { name: 'Older' }))
  expect(await screen.findByText('Page 2 of 2')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Newer' })).toHaveAttribute('href', '/profile')
  expect(server.calls(STATS)).toHaveLength(1)
})

test('what failed can be tried again', async () => {
  const server = stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    [STATS]: 'offline',
    [GAMES]: page([]),
  })
  visit('/profile')
  expect(await screen.findByRole('alert')).toHaveTextContent('cannot reach')
  server.routes[STATS] = ok(stats())
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByRole('heading', { name: 'Level 1' })).toBeInTheDocument()
})

test('the account page leads here', async () => {
  stubServer({ 'GET /api/auth/me': ok(ACCOUNT) })
  visit('/account')
  expect(
    await screen.findByRole('link', { name: 'Your profile and statistics' }),
  ).toHaveAttribute('href', '/profile')
})
