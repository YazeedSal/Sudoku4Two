import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ACCOUNT, GUEST, ok, SIGNED_OUT, stubServer, visit } from './test-server'

afterEach(() => vi.unstubAllGlobals())

const heading = () => screen.getByRole('heading', { level: 1 })
const header = () => within(screen.getByRole('banner'))

test.each([
  ['/', 'Sudoku for one, or for two', 'Sudoku4Two'],
  ['/practice', 'Practice', 'Practice - Sudoku4Two'],
  ['/sign-in', 'Sign in', 'Sign in - Sudoku4Two'],
  ['/sign-up', 'Create an account', 'Create an account - Sudoku4Two'],
  ['/forgot-password', 'Forgot your password?', 'Forgot your password? - Sudoku4Two'],
  ['/reset-password', 'Choose a new password', 'Choose a new password - Sudoku4Two'],
  ['/account', 'Your account', 'Your account - Sudoku4Two'],
  ['/nothing/here', 'Page not found', 'Page not found - Sudoku4Two'],
])('%s', (path, name, title) => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit(path)
  expect(heading()).toHaveTextContent(name)
  expect(document.title).toBe(title)
})

test('the home page leads to the board, and focus moves to the new heading', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/')
  expect(document.body).toHaveFocus()
  await userEvent.click(screen.getByRole('link', { name: /^Solo.*own pace/ }))
  await userEvent.click(screen.getByRole('link', { name: 'Play a practice puzzle' }))
  expect(screen.getByRole('grid', { name: 'Sudoku board' })).toBeInTheDocument()
  expect(window.location.pathname).toBe('/practice')
  expect(heading()).toHaveFocus()
  // Neither looking around nor practising makes a guest.
  await userEvent.click(screen.getAllByRole('gridcell')[1])
  await userEvent.keyboard('2')
  expect(server.calls()).toEqual([])
})

test('the home page opens co-op with co-op chosen', async () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/')
  await userEvent.click(screen.getByRole('link', { name: /^Co-op/ }))
  expect(screen.getByRole('radio', { name: /^Co-op/ })).toBeChecked()
})

test('the header offers to sign in and remembers the page', async () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/practice')
  const link = await header().findByRole('link', { name: 'Sign in' })
  expect(link).toHaveAttribute('href', '/sign-in?next=%2Fpractice')
})

test.each([
  ['an account', ACCOUNT],
  ['a guest', GUEST],
])('the header names %s', async (_, user) => {
  stubServer({ 'GET /api/auth/me': ok(user) })
  visit('/')
  const link = await header().findByRole('link', { name: `Your account: ${user.display_name}` })
  expect(link).toHaveAttribute('href', '/account')
})

test('an unreachable server does not stop practice', async () => {
  stubServer({ 'GET /api/auth/me': 'offline' })
  visit('/practice')
  await waitFor(() => expect(header().getByRole('link', { name: 'Sign in' })).toBeVisible())
  expect(screen.getByRole('grid', { name: 'Sudoku board' })).toBeInTheDocument()
})
