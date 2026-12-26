import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { Leaderboard, LeaderboardEntry } from '../contract/rest'
import { ACCOUNT, fail, GUEST, ok, SIGNED_OUT, stubServer, visit } from '../test-server'
import { player } from '../test-social'
import { weekEnd } from './week'

afterEach(() => vi.unstubAllGlobals())

const WEEK = 'GET /api/leaderboard?period=week&scope=everyone'

const entry = (rank: number, name: string, xp: number, is_you = false): LeaderboardEntry => ({
  rank,
  player: player(name.toLowerCase(), name),
  xp,
  is_you,
})

const board = (more: Partial<Leaderboard> = {}): Leaderboard => ({
  period: 'week',
  scope: 'everyone',
  week_starts_at: '2026-12-21T00:00:00Z',
  items: [],
  you: { rank: null, xp: 0, listed: false },
  ...more,
})

test('a visitor gets an explanation, and nothing is asked or made', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/leaderboard')
  expect(await screen.findByText(/who earned the most XP/)).toBeInTheDocument()
  expect(server.calls()).toEqual([])
})

test('shows shared ranks, the end of the week, and your place outside the list', async () => {
  stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    [WEEK]: ok(
      board({
        items: [entry(1, 'Ann', 90), entry(1, 'Bo', 90), entry(3, 'Cy', 10)],
        you: { rank: 77, xp: 5, listed: true },
      }),
    ),
  })
  visit('/leaderboard')
  expect(await screen.findByText('Your place: 77, with 5 XP.')).toBeInTheDocument()
  const places = screen.getAllByRole('row').slice(1)
  expect(places.map((row) => row.firstElementChild!.textContent)).toEqual(['1', '1', '3'])
  expect(
    screen.getByText(`This week ends ${weekEnd('2026-12-21T00:00:00Z')}.`),
  ).toBeInTheDocument()
})

test('your own row is marked, and not repeated below', async () => {
  stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    [WEEK]: ok(
      board({ items: [entry(1, 'Sam', 9, true)], you: { rank: 1, xp: 9, listed: true } }),
    ),
  })
  visit('/leaderboard')
  expect(await screen.findByRole('row', { name: /Sam \(you\)/ })).toHaveClass('you')
  expect(screen.queryByText(/Your place/)).not.toBeInTheDocument()
})

test('switches to all time and to friends', async () => {
  const server = stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    [WEEK]: ok(board()),
    'GET /api/leaderboard?period=all&scope=everyone': ok(
      board({ period: 'all', week_starts_at: null }),
    ),
    'GET /api/leaderboard?period=all&scope=friends': ok(
      board({ period: 'all', scope: 'friends', week_starts_at: null }),
    ),
  })
  visit('/leaderboard')
  expect(await screen.findByText('Nobody has earned XP this week yet.')).toBeInTheDocument()
  expect(screen.getByText(/You have no XP this week yet/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('link', { name: 'All time' }))
  expect(await screen.findByText('Nobody has earned XP yet.')).toBeInTheDocument()
  expect(screen.queryByText(/This week ends/)).not.toBeInTheDocument()
  const players = screen.getByRole('navigation', { name: 'Players' })
  await userEvent.click(within(players).getByRole('link', { name: 'Friends' }))
  expect(await screen.findByRole('link', { name: 'Add friends to compare with them' })).toBeVisible()
  expect(server.calls('GET /api/leaderboard?period=all&scope=friends')).toHaveLength(1)
})

test('a guest sees the place they would have, and why they are not listed', async () => {
  stubServer({
    'GET /api/auth/me': ok(GUEST),
    [WEEK]: ok(board({ you: { rank: 4, xp: 30, listed: false } })),
  })
  // Asking for friends anyway shows everyone: guests have none.
  visit('/leaderboard?scope=friends')
  expect(await screen.findByText(/With 30 XP you would be number 4/)).toHaveTextContent(
    'Guests are not listed',
  )
  expect(screen.queryByRole('navigation', { name: 'Players' })).not.toBeInTheDocument()
})

test('says why it could not load', async () => {
  stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    [WEEK]: fail(429, 'rate_limited', [], { 'Retry-After': '30' }),
  })
  visit('/leaderboard')
  expect(await screen.findByRole('alert')).toHaveTextContent('less than a minute')
})
