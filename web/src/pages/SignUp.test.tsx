import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ACCOUNT, fail, GUEST, ok, SIGNED_OUT, stubServer, visit } from '../test-server'

afterEach(() => vi.unstubAllGlobals())

const SIGN_UP = 'POST /api/auth/sign-up'
const username = () => screen.getByLabelText('Username')
const email = () => screen.getByLabelText('Email')
const password = () => screen.getByLabelText('Password')
const button = () => screen.getByRole('button', { name: /Creat/ })

async function fill(name = ' sam ', mail = ' sam@example.com ', secret = 'password1') {
  await waitFor(() => expect(button()).toBeEnabled())
  await userEvent.type(username(), name)
  await userEvent.type(email(), mail)
  await userEvent.type(password(), secret)
  await userEvent.click(button())
}

test('has what password managers need', () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/sign-up')
  expect(username()).toHaveAttribute('autocomplete', 'username')
  expect(email()).toHaveAttribute('autocomplete', 'email')
  expect(password()).toHaveAttribute('autocomplete', 'new-password')
})

test('creates the account with trimmed names and returns', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT, [SIGN_UP]: ok(ACCOUNT, 201) })
  visit('/sign-up?next=%2Faccount')
  await fill()
  await screen.findByRole('heading', { name: 'Your account' })
  expect(window.location.pathname).toBe('/account')
  expect(server.calls(SIGN_UP)[0].body).toEqual({
    username: 'sam',
    email: 'sam@example.com',
    password: 'password1',
  })
})

test('tells a guest that their progress is kept', async () => {
  stubServer({ 'GET /api/auth/me': ok(GUEST) })
  visit('/sign-up')
  expect(await screen.findByText(/Your progress is kept/)).toHaveTextContent(GUEST.display_name)
})

test('checks every field before sending', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/sign-up')
  await fill('a b', 'nothing', 'short')
  expect(username()).toHaveFocus()
  expect(username()).toHaveAccessibleDescription(/Use 3 to 20 letters/)
  expect(email()).toHaveAccessibleDescription(/Enter an email address/)
  expect(password()).toHaveAccessibleDescription(/Use 8 to 128 characters/)
  expect(server.calls()).toEqual([])

  await userEvent.type(username(), 'x')
  expect(username()).not.toBeInvalid()
})

test.each([
  [fail(409, 'username_taken'), username, /username is taken/],
  [fail(409, 'email_taken'), email, /already an account/],
  [
    fail(422, 'validation_error', [{ field: 'password', message: 'String too short' }]),
    password,
    /Use 8 to 128/,
  ],
])('puts a server refusal at its field: %#', async (reply, field, text) => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT, [SIGN_UP]: reply })
  visit('/sign-up')
  await fill()
  await waitFor(() => expect(field()).toHaveFocus())
  expect(field()).toHaveAccessibleDescription(text)
})

test.each([
  ['offline' as const, /cannot reach/],
  [fail(429, 'rate_limited', [], { 'Retry-After': '3000' }), /about 50 minutes/],
  [fail(409, 'already_signed_in'), /already signed in/],
])('says what happened: %#', async (reply, text) => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT, [SIGN_UP]: reply })
  visit('/sign-up')
  await fill()
  expect(await screen.findByText(text)).toBeInTheDocument()
})
