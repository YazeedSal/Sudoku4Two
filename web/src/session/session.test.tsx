import { act, render, screen, waitFor } from '@testing-library/react'
import { useEffect } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import { ACCOUNT, GUEST, ok, SIGNED_OUT, stubServer, type Reply } from '../test-server'
import { useSession } from './context'
import { SessionProvider } from './SessionProvider'

afterEach(() => vi.unstubAllGlobals())

let session: ReturnType<typeof useSession>
function Probe() {
  const value = useSession()
  useEffect(() => {
    session = value
  })
  const { session: now } = value
  return <p data-testid="who">{now.status === 'signed-in' ? now.user.display_name : now.status}</p>
}

function start() {
  render(
    <SessionProvider>
      <Probe />
    </SessionProvider>,
  )
}
const who = () => screen.getByTestId('who')
const shows = (text: string) => waitFor(() => expect(who()).toHaveTextContent(text))
const guests = 'POST /api/auth/guest'

test('opening the page asks who this is and makes no guest', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  start()
  expect(who()).toHaveTextContent('loading')
  await shows('none')
  expect(server.calls()).toEqual([])
})

test('calls at the same time make one guest, and later calls reuse it', async () => {
  const server = stubServer({ 'GET /api/auth/me': SIGNED_OUT, [guests]: ok(GUEST, 201) })
  start()
  // Also while it is still asking who this is.
  const players = await act(() =>
    Promise.all([session.ensurePlayer(), session.ensurePlayer(), session.ensurePlayer()]),
  )
  expect(players).toEqual([GUEST, GUEST, GUEST])
  await act(() => session.ensurePlayer())
  expect(server.calls(guests)).toHaveLength(1)
  expect(who()).toHaveTextContent(GUEST.display_name)
})

test('a signed-in player gets no guest', async () => {
  const server = stubServer({ 'GET /api/auth/me': ok(ACCOUNT) })
  start()
  expect(await act(() => session.ensurePlayer())).toEqual(ACCOUNT)
  expect(server.calls()).toEqual([])
})

test('unreachable, then ensurePlayer tries again', async () => {
  const server = stubServer({ 'GET /api/auth/me': 'offline', [guests]: 'offline' })
  start()
  await shows('unreachable')
  await expect(act(() => session.ensurePlayer())).rejects.toMatchObject({ code: 'network_error' })

  server.routes['GET /api/auth/me'] = SIGNED_OUT
  server.routes[guests] = ok(GUEST, 201)
  await act(() => session.ensurePlayer())
  expect(who()).toHaveTextContent(GUEST.display_name)
})

test('a 401 from any request ends the session, and the next player is a new guest', async () => {
  const server = stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    'POST /api/games/g1/pause': SIGNED_OUT,
    [guests]: ok(GUEST, 201),
  })
  start()
  await shows('sam')
  await act(() => api('pauseGame', { params: { game_id: 'g1' } }).catch(() => {}))
  expect(who()).toHaveTextContent('none')
  expect(session.session).toEqual({ status: 'none', ended: true })
  await act(() => session.ensurePlayer())
  expect(server.calls(guests)).toHaveLength(1)
})

test('a late reply about an earlier user is ignored', async () => {
  let answer: (reply: Reply) => void = () => {}
  stubServer({
    'GET /api/auth/me': ok(GUEST),
    'POST /api/games/g1/pause': () => new Promise<Reply>((resolve) => (answer = resolve)),
    'POST /api/auth/sign-in': ok(ACCOUNT),
  })
  start()
  await shows(GUEST.display_name)
  const old = api('pauseGame', { params: { game_id: 'g1' } }).catch(() => {})
  await act(() => session.signIn({ identifier: 'sam', password: 'password1' }))
  await act(async () => {
    answer(SIGNED_OUT)
    await old
  })
  expect(who()).toHaveTextContent('sam')
})

test('signing in waits for a guest that is still being made', async () => {
  let answer: (reply: Reply) => void = () => {}
  const server = stubServer({
    'GET /api/auth/me': SIGNED_OUT,
    [guests]: () => new Promise<Reply>((resolve) => (answer = resolve)),
    'POST /api/auth/sign-in': ok(ACCOUNT),
  })
  start()
  await shows('none')
  let done: Promise<unknown> = Promise.resolve()
  act(() => {
    void session.ensurePlayer()
    done = session.signIn({ identifier: 'sam', password: 'password1' })
  })
  await waitFor(() => expect(server.calls(guests)).toHaveLength(1))
  expect(server.calls('POST /api/auth/sign-in')).toHaveLength(0)
  await act(async () => {
    answer(ok(GUEST, 201))
    await done
  })
  expect(who()).toHaveTextContent('sam')
})

test('checks again when the tab is shown again', async () => {
  const server = stubServer({ 'GET /api/auth/me': ok(ACCOUNT) })
  start()
  await shows('sam')
  // One lost request does not sign anyone out.
  server.routes['GET /api/auth/me'] = 'offline'
  await act(async () => void document.dispatchEvent(new Event('visibilitychange')))
  expect(who()).toHaveTextContent('sam')
  server.routes['GET /api/auth/me'] = SIGNED_OUT
  await act(async () => void document.dispatchEvent(new Event('visibilitychange')))
  await shows('none')
})
