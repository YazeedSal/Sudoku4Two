import { ApiError } from '../api/client'
import { friendlyMessage } from '../api/messages'

/** What was being done, where the same code means different things. */
export type Doing =
  | 'add'
  | 'add-by-link'
  | 'request'
  | 'friend'
  | 'block'
  | 'unblock'
  | 'invite'
  | 'join'
  | 'other'

const NOT_FOUND: Record<Doing, string> = {
  add: 'There is no player with this username.',
  'add-by-link': 'This invite link does not work any more. Ask your friend for a new one.',
  request: 'This request is no longer there.',
  friend: 'This player is not in your friends list any more.',
  block: 'This account does not exist any more.',
  unblock: 'This player is not blocked any more.',
  invite: 'This room is no longer open.',
  join: 'This invite is over.',
  other: 'We could not find that.',
}

const LIMIT: Partial<Record<Doing, string>> = {
  add: 'No room for more: you or they have 100 friends, or you have 100 unanswered requests.',
  'add-by-link':
    'No room for more: you or they have 100 friends, or you have 100 unanswered requests.',
  request: 'No room for more friends: you or they already have 100.',
  block: 'You cannot block more than 500 players. Unblock somebody first.',
}

/** What to tell a person about a failed call to the friends or invite endpoints. */
export function socialMessage(error: unknown, doing: Doing): string {
  if (!(error instanceof ApiError)) return friendlyMessage(error)
  switch (error.code) {
    case 'not_found':
      return NOT_FOUND[doing]
    case 'limit_reached':
      return LIMIT[doing] ?? friendlyMessage(error)
    case 'own_account':
      if (doing === 'add-by-link') return 'This is your own invite link. Send it to a friend.'
      if (doing === 'add') return 'That is your own username.'
      return friendlyMessage(error)
    case 'forbidden':
      return 'You need an account for this.'
    case 'room_full':
      return 'This room already has two players.'
    case 'validation_error':
      if (doing === 'add-by-link') return NOT_FOUND['add-by-link']
      return friendlyMessage(error)
    default:
      return friendlyMessage(error)
  }
}
