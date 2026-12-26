import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { SessionProvider } from '../session/SessionProvider'
import { ACCOUNT, fail, GUEST, ok, stubServer } from '../test-server'
import { friend, overview } from '../test-social'
import { InviteFriends } from './InviteFriends'
import { SocialProvider } from './SocialProvider'

beforeEach(() => sessionStorage.clear())
afterEach(() => vi.unstubAllGlobals())

const SEND = 'POST /api/social/invites'
const FRIENDS = [friend('away', 'offline', null, 'Ann'), friend('here', 'online', null, 'Zed')]

function setup(me = ACCOUNT) {
  const server = stubServer({
    'GET /api/auth/me': ok(me),
    'GET /api/social': ok(overview({ friends: FRIENDS })),
    [SEND]: ok(),
  })
  const show = () =>
    render(
      <SessionProvider>
        <SocialProvider>
          <MemoryRouter>
            <InviteFriends gameId="g1" />
          </MemoryRouter>
        </SocialProvider>
      </SessionProvider>,
    )
  return { server, show, page: show() }
}

const opener = () => screen.findByRole('button', { name: /^Invite from your friends/ })
const open = async () => userEvent.click(await opener())

test('lists online friends first and remembers who was asked', async () => {
  const { server, show, page } = setup()
  await open()
  await screen.findByRole('button', { name: 'Invite Zed' })
  expect(screen.getAllByRole('listitem')[0]).toHaveTextContent('Zed')
  await userEvent.click(screen.getByRole('button', { name: 'Invite Zed' }))
  expect(await screen.findByRole('button', { name: 'Invited Zed' })).toBeInTheDocument()
  expect(server.calls(SEND)[0].body).toEqual({ public_id: 'here', game_id: 'g1' })
  page.unmount()
  show()
  await open()
  expect(await screen.findByRole('button', { name: 'Invited Zed' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Invite Ann' })).toBeEnabled()
})

test.each([
  [fail(409, 'room_full'), 'This room already has two players.'],
  [fail(409, 'game_not_active'), 'This game is over.'],
  [fail(404, 'not_found'), 'This room is no longer open.'],
])('a room that takes no more: %o', async (reply, said) => {
  const { server } = setup()
  server.routes[SEND] = reply
  await open()
  await userEvent.click(await screen.findByRole('button', { name: 'Invite Zed' }))
  expect(await screen.findByText(said)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Invite Ann' })).toBeDisabled()
})

test('a friendship that ended is told apart from a room that ended', async () => {
  const { server } = setup()
  server.routes[SEND] = fail(404, 'not_found')
  await open()
  const button = await screen.findByRole('button', { name: 'Invite Zed' })
  server.routes['GET /api/social'] = ok(overview({ friends: [FRIENDS[0]] }))
  await userEvent.click(button)
  expect(await screen.findByText(/not in your friends list/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Invite Ann' })).toBeEnabled()
})

test('a guest sees nothing of it', async () => {
  const { server } = setup(GUEST)
  await vi.waitFor(() => expect(server.sent).toHaveLength(1))
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
  expect(server.calls('GET /api/social')).toHaveLength(0)
})
