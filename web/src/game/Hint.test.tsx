import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { empties, fakeGame, right } from '../test-game'
import { GUEST, ok, stubServer, visit } from '../test-server'
import { discardAll } from './registry'

beforeEach(() => localStorage.clear())
afterEach(() => {
  discardAll()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

const [a] = empties

function setup(options: Parameters<typeof fakeGame>[0] = {}) {
  const game = fakeGame(options)
  const server = stubServer({
    'GET /api/auth/me': ok(GUEST),
    'GET /api/levels?difficulty=easy&page=1&page_size=100': ok({
      items: [],
      page: 1,
      page_size: 100,
      total: 0,
    }),
    ...game.routes,
  })
  visit('/play/g1')
  return { game, server }
}

const ready = () => screen.findByRole('grid', { name: 'Sudoku board' })
const cell = (index: number) => screen.getAllByRole('gridcell')[index]
const panel = () => screen.getByRole('region', { name: 'Hint' })
const said = () => within(panel()).getByRole('status').textContent
const button = (name: string | RegExp) => screen.getByRole('button', { name })

test('there is no hint button while mistakes are hidden', async () => {
  setup({ showMistakes: false })
  await ready()
  expect(screen.queryByRole('button', { name: 'Hint' })).not.toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Hint' })).not.toBeInTheDocument()
})

test('the first hint says what it costs before anything is asked', async () => {
  const user = userEvent.setup()
  const { server } = setup()
  await ready()
  await user.click(button('Hint'))
  expect(said()).toContain('no bonus XP for speed or no mistakes')
  await user.click(button('Not now'))
  expect(said()).toBe('')
  expect(server.calls('POST /api/games/g1/hint')).toHaveLength(0)
  await waitFor(() => expect(button('Hint')).toHaveFocus())
})

test('where to look first, then why, with the cells named', async () => {
  const user = userEvent.setup()
  setup()
  await ready()
  await user.click(button('Hint'))
  await user.click(button('Show hint'))
  await waitFor(() => expect(said()).toContain('Look at box 1.'))
  expect(said()).not.toContain('It can only go here')
  expect(cell(a).getAttribute('aria-label')).toContain('hint: look here')
  expect(cell(a).getAttribute('aria-label')).not.toContain('put')

  expect(button('Explain')).toHaveFocus()
  await user.keyboard('{Enter}')
  expect(said()).toContain('It can only go here.')
  expect(cell(a).getAttribute('aria-label')).toContain(`hint: put ${right(a)} here`)
  // The player places the digit; then the hint is gone.
  expect(cell(a).getAttribute('aria-label')).toContain('empty')
  fireEvent.click(cell(a))
  fireEvent.keyDown(document.body, { key: String(right(a)) })
  expect(said()).toBe('')
  expect(cell(a).getAttribute('aria-label')).not.toContain('hint')

  // No second warning.
  await user.click(button('Hint'))
  await waitFor(() => expect(said()).toContain('Look at box 1.'))
})

test('a hint is covered while paused', async () => {
  const user = userEvent.setup()
  setup()
  await ready()
  await user.click(button('Hint'))
  await user.click(button('Show hint'))
  await waitFor(() => expect(said()).toContain('Look at'))
  await user.click(button('Pause'))
  expect(said()).toBe('')
})

test('a solved game says that hints were used', async () => {
  const user = userEvent.setup()
  const { solution } = await import('../test-game')
  const grid = [...solution].map((d, i) => (i === a ? '0' : d)).join('')
  setup({ grid })
  await ready()
  await user.click(button('Hint'))
  await user.click(button('Show hint'))
  await waitFor(() => expect(said()).toContain('Look at'))
  fireEvent.click(cell(a))
  fireEvent.keyDown(document.body, { key: String(right(a)) })
  await screen.findByRole('heading', { name: 'Solved!' })
  expect(screen.getByText(/No bonuses or best time with hints/)).toBeInTheDocument()
  expect(screen.queryByText(/best time!/)).not.toBeInTheDocument()
})
