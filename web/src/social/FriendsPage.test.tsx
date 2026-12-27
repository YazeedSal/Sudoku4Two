import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { SocialOverview } from '../contract/rest'
import { ACCOUNT, fail, GUEST, ok, SIGNED_OUT, stubServer, visit } from '../test-server'
import { friend, invite, overview, player } from '../test-social'

beforeEach(() => sessionStorage.clear())
afterEach(() => vi.unstubAllGlobals())

const SETTINGS = { status_hidden: false, invite_code: 'ABCDEFGHJK' }
const sent = '2026-12-26T10:00:00Z'

function setup(social: Partial<SocialOverview> = {}, path = '/friends') {
  const server = stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    'GET /api/social': ok(overview(social)),
    'GET /api/social/blocks': ok({ items: [] }),
    'GET /api/social/settings': ok(SETTINGS),
  })
  visit(path)
  return server
}

const section = async (name: string) => within(await screen.findByRole('region', { name }))
const press = (name: string | RegExp) =>
  userEvent.click(screen.getByRole('button', { name }))

test.each([
  ['a visitor', SIGNED_OUT, false],
  ['a guest', ok(GUEST), true],
])('tells %s that an account is needed, and makes no guest', async (_, me, guest) => {
  const server = stubServer({ 'GET /api/auth/me': me })
  visit('/friends')
  const link = await screen.findByRole('link', { name: 'Create an account' })
  expect(link).toHaveAttribute('href', '/sign-up?next=%2Ffriends')
  expect(screen.queryByText(/progress as a guest is kept/) !== null).toBe(guest)
  expect(server.calls()).toEqual([])
})

test('shows friends with their status in words, the available ones first', async () => {
  setup({
    friends: [
      friend('off'),
      friend('busy', 'race', 'hard'),
      friend('solo', 'solo', 'easy'),
      friend('here', 'online'),
      friend('room', 'waiting', 'expert'),
      friend('team', 'coop', 'medium'),
    ],
  })
  const list = await section('Your friends')
  const rows = list.getAllByRole('listitem').map((row) => row.textContent)
  expect(rows.map((text) => text!.split('@')[0].trim())).toEqual([
    'here',
    'room',
    'solo',
    'busy',
    'team',
    'off',
  ])
  for (const words of [
    'Online',
    'Waiting in a room (expert)',
    'Playing solo (easy)',
    'In a race (hard)',
    'In co-op (medium)',
    'Offline',
  ]) {
    expect(list.getByText(words)).toBeInTheDocument()
  }
})

test('an empty page says what to do, and offers the invite link', async () => {
  setup()
  expect(await screen.findByText(/No friends yet/)).toBeInTheDocument()
  const input = await screen.findByLabelText('Invite link')
  expect(input).toHaveValue(`${window.location.origin}/friends/add/ABCDEFGHJK`)
  expect(screen.queryByRole('region', { name: 'Requests for you' })).not.toBeInTheDocument()
})

test('a failed load can be tried again', async () => {
  const server = stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    'GET /api/social': 'offline',
    'GET /api/social/blocks': 'offline',
    'GET /api/social/settings': 'offline',
  })
  visit('/friends')
  expect(await screen.findByRole('alert')).toHaveTextContent('cannot reach')
  server.routes['GET /api/social'] = ok(overview())
  await press('Try again')
  expect(await screen.findByText(/No friends yet/)).toBeInTheDocument()
})

test.each([
  ['requested', 'Request sent to Kim. It waits until they answer.'],
  ['friends', 'You and Kim are now friends.'],
])('adding by username: %s', async (state, said) => {
  const server = setup()
  server.routes['POST /api/social/requests'] = ok({ state, player: player('kim', 'Kim') })
  await userEvent.type(await screen.findByLabelText('Their username'), ' kim ')
  await press('Send request')
  expect(await screen.findByText(said)).toBeInTheDocument()
  expect(server.calls('POST /api/social/requests')[0].body).toEqual({ username: 'kim' })
})

test.each([
  [fail(404, 'not_found'), 'There is no player with this username.'],
  [fail(409, 'own_account'), 'That is your own username.'],
  [fail(409, 'blocked_by_you'), 'You have blocked this player. Unblock them first.'],
  [fail(409, 'limit_reached'), 'No room for more'],
  [fail(429, 'rate_limited', [], { 'Retry-After': '600' }), 'wait about 10 minutes'],
])('adding by username fails: %o', async (reply, said) => {
  const server = setup()
  server.routes['POST /api/social/requests'] = reply
  await userEvent.type(await screen.findByLabelText('Their username'), 'kim')
  await press('Send request')
  expect(await screen.findByText(said, { exact: false })).toBeInTheDocument()
})

test('accepting and declining requests', async () => {
  const server = setup({
    incoming: [
      { player: player('kim', 'Kim'), sent_at: sent },
      { player: player('lee', 'Lee'), sent_at: sent },
    ],
  })
  server.routes['POST /api/social/requests/kim/accept'] = ok({
    state: 'friends',
    player: player('kim', 'Kim'),
  })
  server.routes['POST /api/social/requests/lee/decline'] = ok()
  await userEvent.click(await screen.findByRole('button', { name: 'Accept Kim' }))
  const message = await screen.findByText('You and Kim are now friends.')
  expect(message).toHaveFocus()
  await press('Decline Lee')
  expect(await screen.findByText('The request is removed.')).toBeInTheDocument()
})

test('a sent request only ever waits, and can be cancelled', async () => {
  const server = setup({ outgoing: [{ player: player('kim', 'Kim'), sent_at: sent }] })
  server.routes['POST /api/social/requests/kim/cancel'] = fail(404, 'not_found')
  const list = await section('Requests you sent')
  expect(list.getByText('Waiting for an answer')).toBeInTheDocument()
  expect(document.body.textContent).not.toMatch(/declined|blocked you/i)
  await press('Cancel the request to Kim')
  expect(await screen.findByText('This request is no longer there.')).toBeInTheDocument()
})

test.each([
  ['Remove Kim', 'Yes, remove', 'friends/kim/remove', 'Kim is removed from your friends.'],
  ['Block Kim', 'Yes, block', 'blocks/kim', 'Kim is blocked.'],
])('%s asks first', async (button, yes, path, said) => {
  const server = setup({ friends: [friend('kim', 'online', null, 'Kim')] })
  const call = `POST /api/social/${path}`
  server.routes[call] = ok()
  await userEvent.click(await screen.findByRole('button', { name: button }))
  await press('Cancel')
  expect(screen.getByRole('button', { name: button })).toHaveFocus()
  expect(server.calls(call)).toHaveLength(0)
  await press(button)
  await press(yes)
  expect(await screen.findByText(said)).toBeInTheDocument()
  expect(server.calls(call)).toHaveLength(1)
})

test('blocked players are listed and can be unblocked after a question', async () => {
  const server = setup()
  server.routes['GET /api/social/blocks'] = ok({ items: [player('kim', 'Kim')] })
  server.routes['POST /api/social/blocks/kim/unblock'] = ok()
  await userEvent.click(await screen.findByRole('button', { name: 'Unblock Kim' }))
  server.routes['GET /api/social/blocks'] = ok({ items: [] })
  await press('Yes, unblock')
  expect(await screen.findByText('Kim is no longer blocked.')).toBeInTheDocument()
  expect(await screen.findByText('You have not blocked anybody.')).toBeInTheDocument()
})

test('copying the link and making a new one', async () => {
  const user = userEvent.setup()
  const server = setup()
  server.routes['POST /api/social/invite-code'] = ok({ ...SETTINGS, invite_code: 'NEWCODE234' })
  await user.click(await screen.findByRole('button', { name: 'Copy link' }))
  expect(await screen.findByText('Link copied.')).toBeInTheDocument()
  expect(await navigator.clipboard.readText()).toContain('/friends/add/ABCDEFGHJK')
  await user.click(screen.getByRole('button', { name: 'Make a new link' }))
  expect(server.calls('POST /api/social/invite-code')).toHaveLength(0)
  await user.click(screen.getByRole('button', { name: 'Yes, make a new link' }))
  await waitFor(() =>
    expect(screen.getByLabelText('Invite link')).toHaveValue(
      `${window.location.origin}/friends/add/NEWCODE234`,
    ),
  )
  expect(screen.getByText(/old one no longer works/)).toBeInTheDocument()
})

test('hiding one’s status', async () => {
  const server = setup()
  server.routes['PATCH /api/social/settings'] = ok({ ...SETTINGS, status_hidden: true })
  const box = await screen.findByRole('checkbox', { name: 'Hide my status from friends' })
  await userEvent.click(box)
  expect(await screen.findByText('Friends now see you as offline.')).toBeInTheDocument()
  expect(box).toBeChecked()
  expect(server.calls('PATCH /api/social/settings')[0].body).toEqual({ status_hidden: true })
})

test('invitations are listed here, and the notice is not repeated', async () => {
  setup({ invites: [invite('i1')] })
  const list = await section('Invitations')
  expect(list.getByText('Sam invites you to a race, medium.')).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Invitation' })).not.toBeInTheDocument()
})

const BY_CODE = 'POST /api/social/requests/by-code'

test('an invite link sends nothing until the button is pressed', async () => {
  const server = setup({}, '/friends/add/abcdefghjk')
  server.routes[BY_CODE] = ok({ state: 'requested', player: player('kim', 'Kim') })
  const button = await screen.findByRole('button', { name: 'Send friend request' })
  expect(server.calls()).toEqual([])
  await userEvent.click(button)
  expect(await screen.findByText(/Request sent to Kim/)).toHaveFocus()
  expect(server.calls(BY_CODE)[0].body).toEqual({ invite_code: 'ABCDEFGHJK' })
})

test.each([
  [fail(404, 'not_found'), 'This invite link does not work any more'],
  [fail(422, 'validation_error'), 'This invite link does not work any more'],
  [fail(409, 'own_account'), 'This is your own invite link'],
])('an invite link that fails: %o', async (reply, said) => {
  const server = setup({}, '/friends/add/ABCDEFGHJK')
  server.routes[BY_CODE] = reply
  await userEvent.click(await screen.findByRole('button', { name: 'Send friend request' }))
  expect(await screen.findByText(said, { exact: false })).toBeInTheDocument()
})

test.each([
  ['a visitor', SIGNED_OUT],
  ['a guest', ok(GUEST)],
])('an invite link brings %s back after signing up', async (_, me) => {
  const server = stubServer({ 'GET /api/auth/me': me })
  visit('/friends/add/ABCDEFGHJK')
  const link = await screen.findByRole('link', { name: 'Create an account' })
  expect(link).toHaveAttribute('href', '/sign-up?next=%2Ffriends%2Fadd%2FABCDEFGHJK')
  expect(server.calls()).toEqual([])
})

test('a notification for an invite that still holds shows it', async () => {
  setup({ invites: [invite('i1')] }, '/friends?invite=i1')
  expect(await section('Invitations')).toBeDefined()
  expect(screen.queryByText(/That invite is over/)).not.toBeInTheDocument()
})

test('a notification for an invite that is over says so', async () => {
  setup({}, '/friends?invite=gone')
  expect(
    await screen.findByText('That invite is over. Your friend can send you a new one.'),
  ).toBeInTheDocument()
})
