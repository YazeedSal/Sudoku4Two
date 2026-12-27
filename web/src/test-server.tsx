// A stand-in for the server in tests: it answers by operation, and records what was asked.
import { render } from '@testing-library/react'
import { vi } from 'vitest'
import App from './App'
import type { ErrorCode, FieldError, Me } from './contract/rest'

export const GUEST: Me = {
  user_id: 'u1',
  is_guest: true,
  display_name: 'Calm Otter 1234',
  username: null,
  email: null,
  created_at: '2026-12-01T10:00:00Z',
}

export const ACCOUNT: Me = {
  ...GUEST,
  user_id: 'u2',
  is_guest: false,
  display_name: 'sam',
  username: 'sam',
  email: 'sam@example.com',
}

export interface Reply {
  status: number
  body: unknown
  headers?: Record<string, string>
}

export const ok = (body: unknown = { ok: true }, status = 200): Reply => ({ status, body })

export const fail = (
  status: number,
  code: ErrorCode,
  fields: FieldError[] = [],
  headers?: Record<string, string>,
): Reply => ({ status, headers, body: { error: { code, message: 'Server text.', fields } } })

export const SIGNED_OUT = fail(401, 'unauthorized')

/** `'offline'` never reaches the server. A function can answer later, or differently. */
type Answer =
  | Reply
  | 'offline'
  | ((body: unknown) => Reply | 'offline' | Promise<Reply | 'offline'>)

/** What a signed-in account is polled for, unless a test says otherwise. */
export const NOBODY = { friends: [], incoming: [], outgoing: [], invites: [] }
const POLL = 'GET /api/social'
const HEALTH = 'GET /api/health'
// What the account page asks about notifications: not set up, unless a test says otherwise.
const PUSH = 'GET /api/push'
const NO_PUSH = { available: false, public_key: null, subscriptions: [] }

export interface Sent {
  call: string
  body: unknown
}

/** Routes are written as "POST /api/auth/sign-in". The first one asked on load is getMe. */
export function stubServer(routes: Record<string, Answer>) {
  const sent: Sent[] = []
  vi.stubGlobal('fetch', async (url: string, init: RequestInit) => {
    const call = `${init.method} ${url}`
    const body = init.body ? JSON.parse(String(init.body)) : undefined
    sent.push({ call, body })
    let answer =
      routes[call] ??
      (call === POLL ? ok(NOBODY) : call === PUSH ? ok(NO_PUSH) : call === HEALTH ? 'offline' : undefined)
    if (!answer) throw new Error(`Unexpected request: ${call}`)
    if (typeof answer === 'function') answer = await answer(body)
    if (answer === 'offline') throw new TypeError('Failed to fetch')
    return new Response(JSON.stringify(answer.body), {
      status: answer.status,
      headers: answer.headers,
    })
  })
  return {
    sent,
    routes,
    /** The requests that match. Without one: all but the check of who is signed in and the poll. */
    calls: (call?: string) =>
      sent.filter((s) => (call ? s.call === call : ![POLL, PUSH, HEALTH, 'GET /api/auth/me'].includes(s.call))),
  }
}

export function visit(path: string) {
  window.history.pushState(null, '', path)
  return render(<App />)
}
