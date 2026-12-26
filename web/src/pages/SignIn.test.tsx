import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ACCOUNT, fail, GUEST, ok, SIGNED_OUT, stubServer, visit, type Reply } from '../test-server'

afterEach(() => vi.unstubAllGlobals())

const SIGN_IN = 'POST /api/auth/sign-in'
const who = () => screen.getByLabelText('Email or username')
const password = () => screen.getByLabelText('Password')
const button = () => screen.getByRole('button', { name: /Sign(ing)? in/ })

async function fill(identifier = '  sam ', secret = ' pass word ') {
  await waitFor(() => expect(button()).toBeEnabled())
  if (identifier) await userEvent.type(who(), identifier)
  if (secret) await userEvent.type(password(), secret)
  await userEvent.click(button())
}

test('has what password managers need, and can show the password', async () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/sign-in')
  expect(who()).toHaveAttribute('autocomplete', 'username')
  expect(password()).toHaveAttribute('autocomplete', 'current-password')
  expect(password()).toHaveAttribute('type', 'password')
  const show = screen.getByRole('button', { name: 'Show password' })
  await userEvent.click(show)
  expect(password()).toHaveAttribute('type', 'text')
  expect(show).toHaveAttribute('aria-pressed', 'true')
})

test('trims the name, not the password, and goes back where the person came from', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT, [SIGN_IN]: ok(ACCOUNT) })
  visit('/sign-in?next=%2Fpractice')
  await fill()
  await screen.findByRole('grid')
  expect(window.location.pathname).toBe('/practice')
  expect(server.calls(SIGN_IN)[0].body).toEqual({ identifier: 'sam', password: ' pass word ' })
  expect(window.location.href).not.toContain('pass')
  expect(Object.values(localStorage).join()).not.toContain('pass')
})

test.each([
  '//evil.example',
  '/\\evil.example',
  'https:evil.example',
  'https://evil.example/x',
  '/..//evil.example',
])('does not follow ?next=%s', async (next) => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT, [SIGN_IN]: ok(ACCOUNT) })
  visit(`/sign-in?next=${encodeURIComponent(next)}`)
  await fill()
  await screen.findByRole('heading', { name: 'Sudoku for one, or for two' })
  expect(window.location.pathname).toBe('/')
  expect(window.location.hostname).toBe('localhost')
})

test('empty fields are not sent, and the first one gets the focus', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/sign-in')
  await fill('', '')
  expect(who()).toHaveFocus()
  expect(who()).toHaveAccessibleDescription('Enter your email or username.')
  expect(password()).toBeInvalid()
  expect(server.calls()).toEqual([])
})

test('a wrong password is said at the password', async () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT, [SIGN_IN]: fail(401, 'invalid_credentials') })
  visit('/sign-in')
  await fill()
  await waitFor(() => expect(password()).toHaveFocus())
  expect(password()).toHaveAccessibleDescription('Wrong email, username or password.')
  expect(button()).not.toHaveAttribute('aria-disabled')
})

test.each([
  ['offline' as const, /cannot reach the server/],
  [fail(429, 'rate_limited', [], { 'Retry-After': '600' }), /wait about 10 minutes/],
  [fail(429, 'rate_limited'), /wait a while/],
  [fail(503, 'service_unavailable'), /busy or being updated/],
  [fail(500, 'internal_error'), /went wrong on our side/],
  [fail(403, 'forbidden'), /reload the page/],
  [fail(422, 'validation_error'), /was not accepted/],
])('says what happened: %#', async (reply, text) => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT, [SIGN_IN]: reply })
  visit('/sign-in')
  await fill()
  expect(await screen.findByText(text)).toHaveAttribute('role', 'alert')
  expect(screen.queryByText('Server text.')).not.toBeInTheDocument()
})

test('cannot be sent twice at once', async () => {
  let answer: (reply: Reply) => void = () => {}
  const server = stubServer({
    'GET /api/auth/me': SIGNED_OUT,
    [SIGN_IN]: () => new Promise<Reply>((resolve) => (answer = resolve)),
  })
  visit('/sign-in')
  await fill()
  expect(button()).toHaveTextContent('Signing in…')
  await userEvent.click(button())
  await userEvent.type(password(), '{Enter}')
  expect(server.calls(SIGN_IN)).toHaveLength(1)
  answer(ok(ACCOUNT))
})

test('warns a guest that their progress stays behind', async () => {
  stubServer({ 'GET /api/auth/me': ok(GUEST) })
  visit('/sign-in')
  expect(await screen.findByText(/progress is left behind/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Sign up instead/ })).toHaveAttribute('href', '/sign-up')
})

test('a guest who could not be recognised at first is warned before signing in', async () => {
  const server = stubServer({ 'GET /api/auth/me': 'offline', [SIGN_IN]: ok(ACCOUNT) })
  visit('/sign-in')
  await waitFor(() => expect(button()).toBeEnabled())
  server.routes['GET /api/auth/me'] = ok(GUEST)
  await fill()
  expect(await screen.findByText(/progress is left behind/)).toBeInTheDocument()
  expect(server.calls(SIGN_IN)).toHaveLength(0)
  await userEvent.click(button())
  await waitFor(() => expect(server.calls(SIGN_IN)).toHaveLength(1))
})

test('says so when already signed in', async () => {
  stubServer({ 'GET /api/auth/me': ok(ACCOUNT) })
  visit('/sign-in')
  expect(await screen.findByText('You are signed in as sam.')).toHaveFocus()
  expect(screen.queryByLabelText('Password')).not.toBeInTheDocument()
})
