import { afterEach, describe, expect, test, vi } from 'vitest'
import { fail, ok, stubServer } from '../test-server'
import { api, ApiError, TIMEOUT_MS, watchRequests } from './client'
import { friendlyMessage } from './messages'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

const caught = (promise: Promise<unknown>) =>
  promise.then(
    () => expect.fail('expected a failure'),
    (error: unknown) => error as ApiError,
  )

test('builds the request from the operation', async () => {
  const fetch = vi.fn(async (_url: string, _init: RequestInit) => new Response('{"ok":true}'))
  vi.stubGlobal('fetch', fetch)

  await api('listLevels', { query: { difficulty: 'easy', page: 2 } })
  expect(fetch.mock.calls[0][0]).toBe('/api/levels?difficulty=easy&page=2')
  expect(fetch.mock.calls[0][1]).toMatchObject({ method: 'GET', body: undefined })

  await api('getGame', { params: { game_id: 'a/b' } })
  expect(fetch.mock.calls[1][0]).toBe('/api/games/a%2Fb')

  await api('signIn', { body: { identifier: 'sam', password: 'secret' } })
  expect(fetch.mock.calls[2]).toMatchObject([
    '/api/auth/sign-in',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{"identifier":"sam","password":"secret"}',
    },
  ])
})

test('calls are checked by the compiler', () => {
  const never = () => {
    // @ts-expect-error a sign-in needs a body
    void api('signIn')
    // @ts-expect-error the body is the wrong shape
    void api('signIn', { body: { identifier: 'sam' } })
    // @ts-expect-error a game needs its id
    void api('getGame', { params: {} })
    // @ts-expect-error getMe takes no body
    void api('getMe', { body: {} })
    void api('getMe').then((me) => {
      // @ts-expect-error not part of the reply
      return me.password
    })
  }
  expect(never).toBeTypeOf('function')
})

test('the contract error becomes an ApiError', async () => {
  stubServer({
    'POST /api/auth/sign-up': fail(
      429,
      'rate_limited',
      [{ field: 'email', message: 'x' }],
      { 'Retry-After': '90' },
    ),
  })
  const error = await caught(
    api('signUp', { body: { username: 'sam', email: 'a@b.co', password: 'password1' } }),
  )
  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({
    code: 'rate_limited',
    status: 429,
    message: 'Server text.',
    fields: [{ field: 'email', message: 'x' }],
    retryAfter: 90,
  })
  expect(friendlyMessage(error)).toMatch('about 2 minutes')
})

test('no reply is a network error', async () => {
  stubServer({ 'GET /api/auth/me': 'offline' })
  const error = await caught(api('getMe'))
  expect(error).toMatchObject({ code: 'network_error', status: 0 })
  expect(friendlyMessage(error)).toMatch('cannot reach the server')
})

test.each([
  [502, '<html>Bad gateway</html>'],
  [200, '<!doctype html>'],
  [500, '{"detail":"other"}'],
  [500, 'null'],
])('a %s reply that is not the contract (%s)', async (status, body) => {
  vi.stubGlobal('fetch', async () => new Response(body, { status }))
  expect(await caught(api('getMe'))).toMatchObject({ code: 'invalid_response', status })
})

describe('stopping', () => {
  // Like the real fetch: it ends only when told to.
  const hang = () =>
    vi.stubGlobal(
      'fetch',
      (_: string, { signal }: RequestInit) =>
        new Promise((_resolve, reject) =>
          signal!.addEventListener('abort', () => reject(new DOMException('', 'AbortError'))),
        ),
    )

  test('through the signal: an AbortError, not an ApiError', async () => {
    hang()
    const controller = new AbortController()
    const call = caught(api('getMe', { signal: controller.signal }))
    controller.abort()
    expect((await call).name).toBe('AbortError')
  })

  test('before it starts: nothing is sent', async () => {
    const server = stubServer({ 'GET /api/auth/me': ok() })
    const call = caught(api('getMe', { signal: AbortSignal.abort() }))
    expect((await call).name).toBe('AbortError')
    expect(server.sent).toHaveLength(0)
  })

  test('a server that never answers is a network error', async () => {
    vi.useFakeTimers()
    hang()
    const call = caught(api('getMe'))
    await vi.advanceTimersByTimeAsync(TIMEOUT_MS)
    expect(await call).toMatchObject({ code: 'network_error' })
  })
})

test('watchers hear of a lost session, and not of a wrong password', async () => {
  const lost = vi.fn()
  const stop = watchRequests(() => lost)
  stubServer({
    'POST /api/auth/sign-in': fail(401, 'invalid_credentials'),
    'GET /api/auth/me': fail(401, 'unauthorized'),
  })
  await caught(api('signIn', { body: { identifier: 'a', password: 'b' } }))
  expect(lost).not.toHaveBeenCalled()
  await caught(api('getMe'))
  expect(lost).toHaveBeenCalledOnce()
  stop()
  await caught(api('getMe'))
  expect(lost).toHaveBeenCalledOnce()
})
