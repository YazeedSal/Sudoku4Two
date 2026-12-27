import { ApiError, type ApiErrorCode } from './client'

const UNREACHABLE = 'We cannot reach the server. Check your internet connection and try again.'
const BROKEN = 'Something went wrong on our side. Please try again in a moment.'

// Every code has a text: the compiler complains when the contract gains one.
const MESSAGES: Record<ApiErrorCode, string> = {
  network_error: UNREACHABLE,
  service_unavailable: 'The server is busy or being updated. Please try again in a moment.',
  invalid_response: BROKEN,
  internal_error: BROKEN,
  method_not_allowed: BROKEN,
  validation_error: 'Something you typed was not accepted. Please check it and try again.',
  unauthorized: 'You were signed out. Please sign in again.',
  forbidden: 'That is not allowed. Please reload the page and try again.',
  not_found: 'We could not find that.',
  username_taken: 'That username is taken. Please choose another one.',
  email_taken: 'There is already an account with this email. Try signing in.',
  already_signed_in: 'You are already signed in. Sign out before making another account.',
  invalid_credentials: 'That password is not correct.',
  invalid_token: 'This reset link does not work any more.',
  penalty: 'Wrong digit. You can play again in a few seconds.',
  rate_limited: 'Too many tries. Please wait a while and try again.',
  room_full: 'That room is full.',
  not_joined: 'You are not in this game.',
  game_not_active: 'This game is over.',
  game_paused: 'This game is paused.',
  given_cell: 'That digit is part of the puzzle and cannot be changed.',
  cell_filled: 'That cell already has a digit.',
  move_id_reused: BROKEN,
  tournament_not_running: 'This tournament is not running.',
  tournament_started: 'This tournament has already started.',
  join_closed: 'It is too late to join this tournament.',
  wrong_puzzle: 'You have moved on to another puzzle. Please reload the page.',
  skip_not_ready: 'You cannot skip another puzzle yet.',
  own_account: 'That is your own account.',
  blocked_by_you: 'You have blocked this player. Unblock them first.',
  limit_reached: 'The limit for this has been reached.',
  push_unavailable: 'Notifications are not available right now.',
  push_endpoint_refused: 'Notifications do not work with this browser.',
  hints_off: 'There are no hints in a game that hides mistakes.',
  wrong_player: 'This result belongs to another player.',
  wrong_grid: 'This is not the solution of the level.',
  email_unavailable: 'This site cannot send email at the moment.',
}

function wait(seconds: number): string {
  if (seconds < 60) return 'less than a minute'
  const minutes = Math.ceil(seconds / 60)
  return minutes === 1 ? 'about a minute' : `about ${minutes} minutes`
}

/** What to tell a person about a failed call. */
export function friendlyMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return BROKEN
  if (error.code === 'rate_limited' && error.retryAfter !== null) {
    return `Too many tries. Please wait ${wait(error.retryAfter)} and try again.`
  }
  return MESSAGES[error.code] ?? BROKEN
}
