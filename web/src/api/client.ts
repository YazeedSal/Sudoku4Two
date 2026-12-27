/**
 * The one way to call the server. A call is checked against the contract by operation id:
 *
 *   const me = await api('signIn', { body: { identifier, password } })
 *   const game = await api('getGame', { params: { game_id }, signal })
 *
 * A failed call throws an `ApiError`. A call stopped through `signal` throws the usual
 * `AbortError` instead.
 */
import type { Endpoints, ErrorCode, FieldError } from '../contract/rest'

export type Operation = keyof Endpoints

type Part<Name extends string, T> = T extends null
  ? { [K in Name]?: never }
  : { [K in Name]: T }

export type CallOptions<Op extends Operation> = Part<'params', Endpoints[Op]['params']> &
  Part<'query', Endpoints[Op]['query']> &
  Part<'body', Endpoints[Op]['body']> & { signal?: AbortSignal }

// The options argument may be left out when nothing in it is required.
type CallArgs<Op extends Operation> =
  Record<never, never> extends CallOptions<Op>
    ? [options?: CallOptions<Op>]
    : [options: CallOptions<Op>]

// The compiler checks this against the contract: every operation, with its method and path.
const ROUTES: { [Op in Operation]: [Endpoints[Op]['method'], Endpoints[Op]['path']] } = {
  deleteAccount: ['POST', '/api/auth/delete'],
  createGuest: ['POST', '/api/auth/guest'],
  getMe: ['GET', '/api/auth/me'],
  changeDisplayName: ['PATCH', '/api/auth/me'],
  changePassword: ['POST', '/api/auth/password'],
  requestPasswordReset: ['POST', '/api/auth/password-reset'],
  resetPassword: ['POST', '/api/auth/password-reset/confirm'],
  signIn: ['POST', '/api/auth/sign-in'],
  signOut: ['POST', '/api/auth/sign-out'],
  signOutEverywhere: ['POST', '/api/auth/sign-out-all'],
  signUp: ['POST', '/api/auth/sign-up'],
  downloadLevels: ['POST', '/api/offline/levels'],
  submitOfflineResult: ['POST', '/api/offline/results'],
  startSoloGame: ['POST', '/api/games'],
  getGame: ['GET', '/api/games/{game_id}'],
  submitMove: ['POST', '/api/games/{game_id}/moves'],
  getHint: ['POST', '/api/games/{game_id}/hint'],
  pauseGame: ['POST', '/api/games/{game_id}/pause'],
  resumeGame: ['POST', '/api/games/{game_id}/resume'],
  listLevels: ['GET', '/api/levels'],
  getMyStats: ['GET', '/api/me/stats'],
  listMyGames: ['GET', '/api/me/games'],
  createRoom: ['POST', '/api/rooms'],
  getRoomByCode: ['GET', '/api/rooms/{join_code}'],
  pollQuickMatch: ['POST', '/api/match'],
  cancelQuickMatch: ['POST', '/api/match/cancel'],
  listTournaments: ['GET', '/api/tournaments'],
  createTournament: ['POST', '/api/tournaments'],
  getTournamentByCode: ['GET', '/api/tournaments/by-code/{join_code}'],
  getTournament: ['GET', '/api/tournaments/{tournament_id}'],
  joinTournament: ['POST', '/api/tournaments/{tournament_id}/join'],
  startTournament: ['POST', '/api/tournaments/{tournament_id}/start'],
  cancelTournament: ['POST', '/api/tournaments/{tournament_id}/cancel'],
  getTournamentPlay: ['GET', '/api/tournaments/{tournament_id}/play'],
  submitTournamentMove: ['POST', '/api/tournaments/{tournament_id}/moves'],
  skipTournamentPuzzle: ['POST', '/api/tournaments/{tournament_id}/skip'],
  getTournamentStandings: ['GET', '/api/tournaments/{tournament_id}/standings'],
  getSocial: ['GET', '/api/social'],
  listBlocked: ['GET', '/api/social/blocks'],
  getSocialSettings: ['GET', '/api/social/settings'],
  changeSocialSettings: ['PATCH', '/api/social/settings'],
  renewInviteCode: ['POST', '/api/social/invite-code'],
  sendFriendRequest: ['POST', '/api/social/requests'],
  sendFriendRequestByCode: ['POST', '/api/social/requests/by-code'],
  acceptFriendRequest: ['POST', '/api/social/requests/{public_id}/accept'],
  declineFriendRequest: ['POST', '/api/social/requests/{public_id}/decline'],
  cancelFriendRequest: ['POST', '/api/social/requests/{public_id}/cancel'],
  removeFriend: ['POST', '/api/social/friends/{public_id}/remove'],
  blockPlayer: ['POST', '/api/social/blocks/{public_id}'],
  unblockPlayer: ['POST', '/api/social/blocks/{public_id}/unblock'],
  sendRoomInvite: ['POST', '/api/social/invites'],
  acceptRoomInvite: ['POST', '/api/social/invites/{invite_id}/accept'],
  dismissRoomInvite: ['POST', '/api/social/invites/{invite_id}/dismiss'],
  getLeaderboard: ['GET', '/api/leaderboard'],
  getNotificationSettings: ['GET', '/api/notifications/settings'],
  changeNotificationSettings: ['PATCH', '/api/notifications/settings'],
  getPushState: ['GET', '/api/push'],
  addPushSubscription: ['POST', '/api/push/subscriptions'],
  removePushSubscription: ['POST', '/api/push/subscriptions/remove'],
}

/** `network_error`: no reply at all. `invalid_response`: a reply that is not the contract's. */
export type ApiErrorCode = ErrorCode | 'network_error' | 'invalid_response'

export class ApiError extends Error {
  readonly code: ApiErrorCode
  /** The HTTP status, or 0 when there was no reply. */
  readonly status: number
  readonly fields: FieldError[]
  /** Seconds to wait, from `Retry-After`. */
  readonly retryAfter: number | null

  constructor(
    code: ApiErrorCode,
    message: string,
    status = 0,
    fields: FieldError[] = [],
    retryAfter: number | null = null,
  ) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.fields = fields
    this.retryAfter = retryAfter
  }
}

/**
 * Told about every request as it starts. What it returns is called if that request finds
 * there is no session any more.
 */
export type RequestWatcher = () => () => void

const watchers = new Set<RequestWatcher>()

export function watchRequests(watcher: RequestWatcher): () => void {
  watchers.add(watcher)
  return () => {
    watchers.delete(watcher)
  }
}

/** Told after each request whether the server answered at all. */
const reach = new Set<(reached: boolean) => void>()

export function watchReachability(watcher: (reached: boolean) => void): () => void {
  reach.add(watcher)
  return () => {
    reach.delete(watcher)
  }
}

const reached = (yes: boolean) => reach.forEach((watcher) => watcher(yes))

export const TIMEOUT_MS = 20_000

function url(path: string, params: object | undefined, query: object | undefined): string {
  const filled = path.replace(/\{(\w+)\}/g, (_, name: string) =>
    encodeURIComponent(String((params as Record<string, unknown>)[name])),
  )
  const search = new URLSearchParams()
  for (const [name, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null) search.set(name, String(value))
  }
  return search.size > 0 ? `${filled}?${search}` : filled
}

async function errorFrom(response: Response): Promise<ApiError> {
  const header = response.headers.get('Retry-After')
  const retryAfter = header && /^\d+$/.test(header) ? Number(header) : null
  try {
    const { error } = await response.json()
    if (typeof error.code === 'string') {
      return new ApiError(
        error.code,
        String(error.message),
        response.status,
        Array.isArray(error.fields) ? error.fields : [],
        retryAfter,
      )
    }
  } catch {
    // Not JSON, or not the contract's shape: a proxy's error page, for example.
  }
  return new ApiError(
    'invalid_response',
    'The server sent a reply that cannot be read.',
    response.status,
    [],
    retryAfter,
  )
}

export async function api<Op extends Operation>(
  operation: Op,
  ...[options]: CallArgs<Op>
): Promise<Endpoints[Op]['response']> {
  const [method, path] = ROUTES[operation]
  // By way of unknown: the options of all operations together are too much for the compiler.
  const { params, query, body, signal } = ((options as unknown) ?? {}) as {
    params?: object
    query?: object
    body?: unknown
    signal?: AbortSignal
  }
  signal?.throwIfAborted()

  const abort = new AbortController()
  const stop = () => abort.abort()
  signal?.addEventListener('abort', stop, { once: true })
  const timer = setTimeout(stop, TIMEOUT_MS)
  const onUnauthorized = [...watchers].map((watcher) => watcher())

  try {
    const response = await fetch(url(path, params, query), {
      method,
      credentials: 'same-origin',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: abort.signal,
    })
    // 502 and 504 come from a proxy that cannot reach the server.
    reached(response.status !== 502 && response.status !== 504)
    if (!response.ok) {
      const error = await errorFrom(response)
      signal?.throwIfAborted()
      // `invalid_credentials` is also a 401 or 403, but says nothing about the session.
      if (error.code === 'unauthorized') onUnauthorized.forEach((call) => call())
      throw error
    }
    try {
      return (await response.json()) as Endpoints[Op]['response']
    } catch {
      signal?.throwIfAborted()
      throw new ApiError(
        'invalid_response',
        'The server sent a reply that cannot be read.',
        response.status,
      )
    }
  } catch (error) {
    signal?.throwIfAborted()
    if (error instanceof ApiError) throw error
    reached(false)
    throw new ApiError('network_error', 'The server cannot be reached.')
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', stop)
  }
}
