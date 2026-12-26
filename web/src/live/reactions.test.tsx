import { act, fireEvent, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { ServerMessage } from '../contract/live'
import { GUEST, ok, stubServer, visit } from '../test-server'
import { empties } from '../test-game'
import { FakeSocket, joined, socket, state, waiting } from '../test-live'
import { REACT_GAP_MS, REACTION_MS } from './game'
import { SAY_GAP_MS } from './Reactions'
import { discardAll } from './registry'
import { rememberSeat } from './seats'

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  FakeSocket.all = []
  vi.useFakeTimers()
  vi.stubGlobal('WebSocket', FakeSocket)
})
afterEach(() => {
  discardAll()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const later = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
const say = (...messages: ServerMessage[]) => act(() => socket().say(...messages))
const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const news = () => screen.getByRole('status', { name: 'Reactions from the other player' })
const picker = () => screen.getByRole('group', { name: 'Reactions' })
const from = (reaction: string, cell: number | null = null) =>
  say({ type: 'reaction', player_id: 'p2', reaction, cell } as ServerMessage)
const bubble = () => document.querySelector('.bubble')

async function open(mode: 'race' | 'coop' = 'race', first = state(mode)) {
  stubServer({ 'GET /api/auth/me': ok(GUEST) })
  rememberSeat(GUEST.user_id, 'g1')
  visit('/live/g1')
  await later(0)
  act(() => socket().open())
  say(joined(mode), first)
}

test('a reaction is sent by its id, and the next one must wait', async () => {
  await open()
  click('React')
  expect(within(picker()).getByRole('button', { name: 'Well played' })).toHaveFocus()
  expect(within(picker()).queryByRole('button', { name: 'Look here' })).toBeNull()
  click('Good luck')
  expect(socket().of('react')).toEqual([{ type: 'react', reaction: 'good_luck', cell: null }])
  expect(screen.queryByRole('group', { name: 'Reactions' })).toBeNull()
  expect(screen.getByRole('button', { name: 'React' })).toHaveFocus()

  click('React')
  expect(screen.getByRole('button', { name: 'Wow' })).toHaveAttribute('aria-disabled', 'true')
  expect(within(picker()).getByRole('status')).toHaveTextContent('Wait a moment')
  click('Wow')
  expect(socket().of('react')).toHaveLength(1)
  await later(REACT_GAP_MS)
  click('Wow')
  expect(socket().of('react')).toHaveLength(2)
})

test('the server saying no holds the buttons as long as it says', async () => {
  await open()
  click('React')
  click('Wow')
  say({ type: 'reaction_refused', retry_after_ms: 8_000 })
  await later(REACT_GAP_MS)
  click('React')
  expect(screen.getByRole('button', { name: 'Oops' })).toHaveAttribute('aria-disabled', 'true')
  await later(8_000)
  expect(screen.getByRole('button', { name: 'Oops' })).not.toHaveAttribute('aria-disabled')
})

test('the other’s reaction shows by their name for a moment and is read once', async () => {
  await open()
  from('well_played')
  expect(bubble()).toHaveTextContent('Well played')
  expect(bubble()!.closest('.racer')).toHaveTextContent('Bob')
  await later(0)
  expect(news()).toHaveTextContent('Bob: Well played.')
  await later(REACTION_MS)
  expect(bubble()).toBeNull()
  expect(news()).toBeEmptyDOMElement()
})

test('a flood is read out only now and then, with the latest', async () => {
  await open()
  from('wow')
  await later(0)
  from('oops')
  from('heart')
  await later(100)
  expect(news()).toHaveTextContent('Bob: Wow.')
  await later(SAY_GAP_MS)
  expect(news()).toHaveTextContent('Bob: Love it.')
})

test('reactions show while waiting and after the end', async () => {
  await open('race', waiting('race'))
  from('good_luck')
  expect(bubble()!.closest('.seat')).toHaveTextContent('Bob')
  click('React')
  click('Good luck')
  expect(socket().of('react')).toHaveLength(1)
  say(
    state('race', {
      status: 'finished',
      results: ['p1', 'p2'].map((id) => ({
        player_id: id,
        outcome: id === 'p1' ? 'won' : 'lost',
        filled_cells: 1,
        mistakes: 0,
        duration_ms: null,
      })),
    }),
  )
  from('well_played')
  expect(bubble()).toHaveTextContent('Well played')
  await later(REACT_GAP_MS)
  click('React')
  click('Thank you')
  expect(socket().of('react')).toHaveLength(2)
})

test('muting hides them for this game, and can be undone', async () => {
  await open()
  from('wow')
  click('React')
  click('Mute Bob')
  expect(bubble()).toBeNull()
  expect(screen.getByRole('button', { name: 'Unmute Bob' })).toBeVisible()
  from('oops')
  expect(bubble()).toBeNull()
  expect(sessionStorage.getItem('sudoku4two.muted.g1')).toBe('yes')
  click('Unmute Bob')
  from('oops')
  expect(bubble()).toHaveTextContent('Oops')
})

test('reactions can be switched off altogether, and stay off in this browser', async () => {
  await open()
  click('React')
  click('Turn off reactions')
  expect(screen.getByText('Reactions are off.')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Wow' })).toBeNull()
  from('wow')
  expect(bubble()).toBeNull()
  expect(localStorage.getItem('sudoku4two.reactions')).toBe('off')
  click('Turn reactions on')
  from('wow')
  expect(bubble()).toHaveTextContent('Wow')
})

test('the setting is on the Play together page', async () => {
  stubServer({ 'GET /api/auth/me': ok(GUEST) })
  visit('/together')
  const box = screen.getByRole('checkbox', { name: 'Show reactions in games' })
  expect(box).toBeChecked()
  fireEvent.click(box)
  expect(localStorage.getItem('sudoku4two.reactions')).toBe('off')
})

test('in co-op a cell can be pointed at, and the partner sees it ringed', async () => {
  await open('coop')
  click('React')
  click('Look here')
  expect(socket().of('react')).toEqual([])
  expect(within(picker()).getByRole('status')).toHaveTextContent('Choose a cell first')
  click('Close')
  fireEvent.click(screen.getAllByRole('gridcell')[empties[0]])
  click('React')
  click('Look here')
  expect(socket().of('react')).toEqual([
    { type: 'react', reaction: 'look_here', cell: empties[0] },
  ])

  from('look_here', 40)
  const ring = document.querySelector<HTMLElement>('.look-here')!
  expect(ring.style.left).toMatch(/^44\.44/)
  await later(0)
  expect(news()).toHaveTextContent('Bob: Look at row 5, column 5.')
  await later(REACTION_MS)
  expect(document.querySelector('.look-here')).toBeNull()
})

test('alone there is nobody to react to', async () => {
  await open()
  say({ type: 'player_left', player_id: 'p2' })
  click('React')
  expect(screen.getByRole('button', { name: 'Wow' })).toHaveAttribute('aria-disabled', 'true')
})

test('the choice leaves the board and the keys, and going back to them closes it', async () => {
  await open()
  click('React')
  expect(screen.getAllByRole('gridcell')).toHaveLength(81)
  const key = screen.getByRole('button', { name: /^Enter 1,/ })
  expect(key).toBeVisible()
  fireEvent.pointerDown(screen.getAllByRole('gridcell')[0])
  expect(picker()).toBeVisible()
  fireEvent.pointerDown(key)
  expect(screen.queryByRole('group', { name: 'Reactions' })).toBeNull()
  click('React')
  fireEvent.keyDown(picker(), { key: 'Escape' })
  expect(screen.queryByRole('group', { name: 'Reactions' })).toBeNull()
  expect(screen.getByRole('button', { name: 'React' })).toHaveFocus()
})
