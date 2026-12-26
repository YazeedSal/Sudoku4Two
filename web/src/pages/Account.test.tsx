import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ACCOUNT, fail, GUEST, ok, SIGNED_OUT, stubServer, visit } from '../test-server'

afterEach(() => vi.unstubAllGlobals())

const ME = 'GET /api/auth/me'
const NAME = 'PATCH /api/auth/me'
const PASSWORD = 'POST /api/auth/password'
const OUT = 'POST /api/auth/sign-out'
const ALL = 'POST /api/auth/sign-out-all'
const DELETE = 'POST /api/auth/delete'

const click = (name: string | RegExp) => userEvent.click(screen.getByRole('button', { name }))
const nameField = () => screen.getByLabelText('Name other players see')
const current = () => screen.getByLabelText('Current password')
const next = () => screen.getByLabelText('New password')

async function open(routes: Parameters<typeof stubServer>[0]) {
  const server = stubServer({ [ME]: ok(ACCOUNT), ...routes })
  visit('/account')
  await screen.findByRole('heading', { name: 'Display name' })
  return server
}

test('signed out: offers to sign in and come back', async () => {
  stubServer({ [ME]: SIGNED_OUT })
  visit('/account')
  expect(await screen.findByText('You are not signed in.')).toBeInTheDocument()
  expect(screen.getAllByRole('link', { name: 'Sign in' })[1]).toHaveAttribute(
    'href',
    '/sign-in?next=%2Faccount',
  )
})

test('unreachable: can try again', async () => {
  const server = stubServer({ [ME]: 'offline' })
  visit('/account')
  expect(await screen.findByText(/cannot reach/)).toBeInTheDocument()
  server.routes[ME] = ok(ACCOUNT)
  await click('Try again')
  expect(await screen.findByText('sam@example.com')).toBeInTheDocument()
})

test('a guest is offered sign-up, and no sign-out that would lose everything', async () => {
  await open({ [ME]: ok(GUEST) })
  expect(screen.getByRole('link', { name: 'Sign up and keep my progress' })).toHaveAttribute(
    'href',
    '/sign-up?next=%2Faccount',
  )
  expect(screen.queryByRole('button', { name: /Sign out/ })).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Current password')).not.toBeInTheDocument()
})

test('a guest deletes their data without a password', async () => {
  const server = await open({ [ME]: ok(GUEST), [DELETE]: ok() })
  await click('Delete my guest data…')
  expect(server.calls()).toEqual([])
  await click('Delete my guest data for good')
  expect(await screen.findByText('Your guest data is deleted.')).toHaveFocus()
  expect(server.calls(DELETE)[0].body).toEqual({ password: null })
})

test('changes the display name, trimmed, and shows it in the header', async () => {
  const server = await open({ [NAME]: ok({ ...ACCOUNT, display_name: 'Sam I am' }) })
  await userEvent.clear(nameField())
  await userEvent.type(nameField(), '  Sam I am ')
  await click('Save name')
  expect(await screen.findByText('Your name is saved.')).toBeInTheDocument()
  expect(server.calls(NAME)[0].body).toEqual({ new_display_name: 'Sam I am' })
  expect(screen.getByRole('link', { name: 'Your account: Sam I am' })).toBeInTheDocument()
})

test('refuses an empty name, and shows a server refusal at the field', async () => {
  const server = await open({
    [NAME]: fail(422, 'validation_error', [{ field: 'new_display_name', message: 'x' }]),
  })
  await userEvent.clear(nameField())
  await click('Save name')
  expect(nameField()).toHaveFocus()
  expect(server.calls()).toEqual([])
  await userEvent.type(nameField(), 'x')
  await click('Save name')
  await waitFor(() => expect(nameField()).toHaveAccessibleDescription(/ordinary characters/))
})

test('changes the password and empties the fields', async () => {
  const server = await open({ [PASSWORD]: ok(ACCOUNT) })
  expect(current()).toHaveAttribute('autocomplete', 'current-password')
  expect(next()).toHaveAttribute('autocomplete', 'new-password')
  await userEvent.type(current(), 'password1')
  await userEvent.type(next(), 'password2')
  await click('Change password')
  expect(await screen.findByText(/Your password is changed/)).toBeInTheDocument()
  expect(current()).toHaveValue('')
  expect(next()).toHaveValue('')
  expect(server.calls(PASSWORD)[0].body).toEqual({
    current_password: 'password1',
    new_password: 'password2',
  })
})

test('a wrong current password is said at its field and signs nobody out', async () => {
  await open({ [PASSWORD]: fail(403, 'invalid_credentials') })
  await userEvent.type(current(), 'nope')
  await userEvent.type(next(), 'password2')
  await click('Change password')
  await waitFor(() => expect(current()).toHaveFocus())
  expect(current()).toHaveAccessibleDescription('That password is not correct.')
  expect(screen.getByText('sam@example.com')).toBeInTheDocument()
})

test.each([
  ['Sign out', OUT, 'You are signed out.'],
  ['Sign out on all devices', ALL, 'You are signed out on every device.'],
])('%s', async (button, route, text) => {
  const server = await open({ [route]: ok() })
  await click(button)
  expect(await screen.findByText(text)).toHaveFocus()
  expect(server.calls(route)).toHaveLength(1)
  expect(screen.queryByText('sam@example.com')).not.toBeInTheDocument()
})

test('a failed sign-out says so and stays signed in', async () => {
  await open({ [OUT]: 'offline' })
  await click('Sign out')
  expect(await screen.findByText(/cannot reach/)).toBeInTheDocument()
  expect(screen.getByText('sam@example.com')).toBeInTheDocument()
})

test('a session that ended elsewhere is explained', async () => {
  await open({ [ALL]: SIGNED_OUT })
  await click('Sign out on all devices')
  expect(await screen.findByText(/You were signed out/)).toBeInTheDocument()
})

test('deleting needs a second step and the password, and can be cancelled', async () => {
  const server = await open({ [DELETE]: fail(403, 'invalid_credentials') })
  await click('Delete my account…')
  expect(screen.getByText(/It cannot be undone/)).toBeInTheDocument()
  await click('Cancel')
  expect(screen.getByRole('button', { name: 'Delete my account…' })).toHaveFocus()

  await click('Delete my account…')
  await click('Delete my account for good')
  const password = screen.getByLabelText('Your password')
  expect(password).toHaveFocus()
  expect(server.calls()).toEqual([])

  await userEvent.type(password, 'nope')
  await click('Delete my account for good')
  await waitFor(() => expect(password).toHaveAccessibleDescription('That password is not correct.'))

  server.routes[DELETE] = ok()
  await click('Delete my account for good')
  expect(await screen.findByText('Your account is deleted.')).toHaveFocus()
  expect(server.calls(DELETE).at(-1)!.body).toEqual({ password: 'nope' })
})
