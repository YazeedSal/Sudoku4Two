import { ApiError, type ApiErrorCode } from '../api/client'
import { friendlyMessage } from '../api/messages'

export type Doing = 'look' | 'join' | 'create' | 'start' | 'cancel' | 'play'

const NOT_FOUND = 'We could not find that tournament. Check the code, or ask the host.'
const OVER = 'This tournament is over.'

/** The same code means different things at different moments. */
const TEXTS: Partial<Record<Doing, Partial<Record<ApiErrorCode, string>>>> = {
  look: { not_found: NOT_FOUND },
  join: {
    not_found: NOT_FOUND,
    forbidden: 'Public tournaments need an account. Sign up to join.',
    tournament_not_running: OVER,
    join_closed: 'It is too late to join: joining closes 5 minutes before the end.',
    limit_reached: 'This tournament is full: it has 100 players, the most there can be.',
  },
  create: {
    forbidden: 'You need an account to host a tournament.',
    limit_reached:
      'You already host 3 tournaments that have not ended. Cancel one or wait until it ends.',
    service_unavailable:
      'It could not be made right now. Try again, or choose another difficulty or a shorter time.',
    validation_error: 'Check the name, the length and the start. It must start within 7 days.',
  },
  start: { forbidden: 'Only the host can do that.', tournament_not_running: OVER },
  cancel: {
    forbidden: 'Only the host can do that.',
    tournament_started: 'It has already started, so it cannot be cancelled.',
  },
  play: { forbidden: 'Join the tournament first.', not_found: 'You are not in this tournament.' },
}

export function tournamentMessage(error: unknown, doing: Doing = 'look'): string {
  const own = error instanceof ApiError ? TEXTS[doing]?.[error.code] : undefined
  return own ?? friendlyMessage(error)
}
