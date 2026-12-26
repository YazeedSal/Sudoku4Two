import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { discardAll } from '../game/registry'
import { fakeGame } from '../test-game'
import { fail, GUEST, ok, SIGNED_OUT, stubServer, visit } from '../test-server'

beforeEach(() => localStorage.clear())
afterEach(() => {
  discardAll()
  vi.unstubAllGlobals()
})

const level = (number: number, extra: object = {}) => ({
  level_id: `L${number}`,
  difficulty: 'easy',
  number,
  completed: false,
  best_time_ms: null,
  active_game_id: null,
  ...extra,
})
const PAGE = 'GET /api/levels?difficulty=easy&page=1&page_size=20'
const page = (items: object[], total = items.length, number = 1) =>
  ok({ items, page: number, page_size: 20, total })
const guests = 'POST /api/auth/guest'
const button = (name: string) => screen.findByRole('button', { name })

test('looking at the levels makes no guest', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/levels')
  expect(screen.getAllByRole('link', { name: /Easy|Medium|Hard|Expert/ })).toHaveLength(4)
  visit('/levels/easy')
  await button('Show easy levels')
  expect(server.calls()).toEqual([])
})

test('choosing a difficulty makes a guest and lists the levels', async () => {
  const server = stubServer({
    'GET /api/auth/me': SIGNED_OUT,
    [guests]: ok(GUEST, 201),
    [PAGE]: page([
      level(1, { completed: true, best_time_ms: 65_000 }),
      level(2, { active_game_id: 'g1' }),
      level(3),
    ]),
  })
  visit('/levels')
  await userEvent.click(screen.getByRole('link', { name: /Easy/ }))
  await button('Level 1, completed, best time 1:05')
  await button('Level 2, continue')
  await button('Level 3')
  expect(server.calls(guests)).toHaveLength(1)
})

test('starting a level uses the mistake setting, which is remembered', async () => {
  const game = fakeGame({ showMistakes: false })
  const server = stubServer({
    'GET /api/auth/me': ok(GUEST),
    [PAGE]: page([level(3)]),
    'POST /api/games': ok(game.view(), 201),
    'GET /api/levels?difficulty=easy&page=1&page_size=100': page([level(3)]),
    ...game.routes,
  })
  visit('/levels/easy')
  await userEvent.click(await screen.findByRole('checkbox', { name: 'Show mistakes' }))
  await userEvent.click(await button('Level 3'))
  await screen.findByRole('grid')
  expect(server.calls('POST /api/games')[0].body).toEqual({
    level_id: 'L3',
    show_mistakes: false,
  })
  expect(window.location.pathname).toBe('/play/g1')
})

test('continuing opens the same game without starting a new one', async () => {
  const game = fakeGame()
  const server = stubServer({
    'GET /api/auth/me': ok(GUEST),
    [PAGE]: page([level(3, { active_game_id: 'g1' })]),
    'GET /api/levels?difficulty=easy&page=1&page_size=100': page([level(3)]),
    ...game.routes,
  })
  visit('/levels/easy')
  await userEvent.click(await button('Level 3, continue'))
  await screen.findByRole('grid')
  expect(server.calls('POST /api/games')).toHaveLength(0)
})

test('the list is paged', async () => {
  stubServer({
    'GET /api/auth/me': ok(GUEST),
    [PAGE]: page([level(1)], 30),
    'GET /api/levels?difficulty=easy&page=2&page_size=20': page([level(21)], 30, 2),
  })
  visit('/levels/easy')
  await button('Level 1')
  await userEvent.click(screen.getByRole('link', { name: 'Next' }))
  await button('Level 21')
  expect(screen.getByText('Page 2 of 2')).toBeInTheDocument()
  expect(window.location.search).toBe('?page=2')
})

test('errors are explained and can be retried', async () => {
  const server = stubServer({ 'GET /api/auth/me': ok(GUEST), [PAGE]: 'offline' })
  visit('/levels/easy')
  expect(await screen.findByRole('alert')).toHaveTextContent('cannot reach the server')
  server.routes[PAGE] = page([level(1)])
  server.routes['POST /api/games'] = fail(429, 'rate_limited', [], { 'Retry-After': '120' })
  await userEvent.click(await button('Try again'))
  await userEvent.click(await button('Level 1'))
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('about 2 minutes'))
})

test('a guest that cannot be made says why', async () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT, [guests]: fail(429, 'rate_limited') })
  visit('/levels')
  await userEvent.click(screen.getByRole('link', { name: /Hard/ }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Too many tries')
})

test('an unknown difficulty is not a page', () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/levels/impossible')
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Page not found')
})
