import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ACCOUNT, fail, ok, SIGNED_OUT, stubServer, visit } from '../test-server'

afterEach(() => vi.unstubAllGlobals())

const REQUEST = 'POST /api/auth/password-reset'
const CONFIRM = 'POST /api/auth/password-reset/confirm'
const TOKEN = 'abcDEF123_-abcDEF123_-abcDEF123'
const send = () => screen.getByRole('button', { name: 'Send the link' })
const save = () => screen.getByRole('button', { name: 'Save new password' })
const newPassword = () => screen.getByLabelText('New password')

async function request(email: string) {
  await userEvent.type(screen.getByLabelText('Email'), email)
  await userEvent.click(send())
}

test.each(['known@example.com', ' nobody@example.com '])(
  'forgot password says the same for %s',
  async (email) => {
    const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT, [REQUEST]: ok(undefined, 202) })
    visit('/forgot-password')
    await request(email)
    expect(await screen.findByText(/If there is an account with that email/)).toHaveFocus()
    expect(server.calls(REQUEST)[0].body).toEqual({ email: email.trim() })
  },
)

test('forgot password checks the address and reports failures', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT, [REQUEST]: 'offline' })
  visit('/forgot-password')
  await request('nope')
  expect(screen.getByLabelText('Email')).toHaveFocus()
  expect(server.calls()).toEqual([])
  await userEvent.clear(screen.getByLabelText('Email'))
  await request('a@b.co')
  expect(await screen.findByText(/cannot reach/)).toBeInTheDocument()

  server.routes[REQUEST] = fail(429, 'rate_limited', [], { 'Retry-After': '30' })
  await userEvent.click(send())
  expect(await screen.findByText(/less than a minute/)).toBeInTheDocument()
})

test('takes the token out of the address and uses it once', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT, [CONFIRM]: ok() })
  const length = window.history.length
  visit(`/reset-password#token=${TOKEN}`)
  await waitFor(() => expect(window.location.hash).toBe(''))
  expect(window.location.href).not.toContain(TOKEN)
  // Replaced, not added: going back does not bring it back. (visit() adds the one entry.)
  expect(window.history.length).toBe(length + 1)
  expect(newPassword()).toHaveAttribute('autocomplete', 'new-password')

  await userEvent.type(newPassword(), 'password2')
  await userEvent.click(save())
  expect(await screen.findByText(/Your password is changed/)).toHaveFocus()
  expect(server.calls(CONFIRM)[0].body).toEqual({ token: TOKEN, new_password: 'password2' })
  expect(Object.values(localStorage).join() + Object.values(sessionStorage).join()).not.toContain(
    TOKEN,
  )
})

test('a reset ends the session shown in the header', async () => {
  const server = stubServer({ 'GET /api/auth/me': ok(ACCOUNT), [CONFIRM]: ok() })
  visit(`/reset-password#token=${TOKEN}`)
  await screen.findByRole('link', { name: 'Your account: sam' })
  server.routes['GET /api/auth/me'] = SIGNED_OUT
  await userEvent.type(newPassword(), 'password2')
  await userEvent.click(save())
  // The header's link; the page has its own button to sign in.
  await waitFor(() => expect(screen.getAllByRole('link', { name: 'Sign in' })).toHaveLength(2))
})

test('without a token, says to open the link from the email', () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/reset-password')
  expect(screen.getByText(/open the link in the email/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Send me a new link' })).toBeInTheDocument()
})

test.each(['#token=', '#token=short', '#token=bad token with spaces and more'])(
  'a damaged token (%s) is not sent',
  async (hash) => {
    stubServer({ 'GET /api/auth/me': SIGNED_OUT })
    visit(`/reset-password${hash}`)
    expect(screen.getByText(/does not work any more/)).toBeInTheDocument()
    await waitFor(() => expect(window.location.hash).toBe(''))
  },
)

test.each([
  fail(400, 'invalid_token'),
  fail(422, 'validation_error', [{ field: 'token', message: 'x' }]),
])('a used or expired token offers a new link: %#', async (reply) => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT, [CONFIRM]: reply })
  visit(`/reset-password#token=${TOKEN}`)
  await userEvent.type(newPassword(), 'password2')
  await userEvent.click(save())
  expect(await screen.findByText(/does not work any more/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Send me a new link' })).toBeInTheDocument()
})

test('a short password is caught, and a failure keeps the token for another try', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT, [CONFIRM]: 'offline' })
  visit(`/reset-password#token=${TOKEN}`)
  await userEvent.type(newPassword(), 'short')
  await userEvent.click(save())
  expect(newPassword()).toHaveFocus()
  expect(server.calls()).toEqual([])
  await userEvent.type(newPassword(), 'er-now')
  await userEvent.click(save())
  expect(await screen.findByText(/cannot reach/)).toBeInTheDocument()
  server.routes[CONFIRM] = ok()
  await userEvent.click(save())
  expect(await screen.findByText(/Your password is changed/)).toBeInTheDocument()
})
