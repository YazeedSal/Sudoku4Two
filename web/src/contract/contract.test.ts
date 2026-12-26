// The narrowing checks here are type checks: `tsc -b` (make lint) enforces them,
// vitest alone does not.
import { expect, expectTypeOf, test } from 'vitest'
import type {
  ClientMessage,
  ErrorMessage,
  MoveAccepted,
  OpponentProgress,
  ServerMessage,
  SetDigit,
} from './live'
import type { Endpoints, SocialOverview, SoloGame } from './rest'

function describe(message: ServerMessage): string {
  switch (message.type) {
    case 'joined':
      return message.you
    case 'state':
      return String(message.seq)
    case 'player_joined':
      return message.player.display_name
    case 'player_left':
    case 'player_reconnected':
    case 'player_quit':
    case 'player_ready':
    case 'rematch_requested':
      return message.player_id
    case 'countdown_cancelled':
    case 'reaction_refused':
    case 'match_closed':
      return message.type
    case 'reaction':
      return message.reaction
    case 'rematch_ready':
      return message.game_id
    case 'countdown':
      return message.starts_at
    case 'move_accepted':
      expectTypeOf(message).toEqualTypeOf<MoveAccepted>()
      return String(message.changes.length)
    case 'move_rejected':
      return message.reason
    case 'opponent_progress':
      expectTypeOf(message).toEqualTypeOf<OpponentProgress>()
      // @ts-expect-error an opponent's board is not part of this message
      void message.changes
      return String(message.filled_cells)
    case 'partner_cursor':
      return String(message.cell)
    case 'finished':
      return message.status
    case 'error':
      expectTypeOf(message).toEqualTypeOf<ErrorMessage>()
      return message.code
    case 'pong':
      return String(message.ping_id)
    default: {
      // Fails to compile if a message type is not handled above.
      const unhandled: never = message
      return unhandled
    }
  }
}

function cellOf(message: ClientMessage): number | null {
  if (message.type === 'cursor') return message.cell
  if (message.type !== 'move') return null
  if (message.action.kind === 'set') expectTypeOf(message.action).toEqualTypeOf<SetDigit>()
  return message.action.cell
}

test('messages narrow on their type', () => {
  expect(describe({ type: 'player_left', player_id: 'p2' })).toBe('p2')
  expect(
    cellOf({ type: 'move', move_id: 'move-0001', action: { kind: 'set', cell: 4, digit: 2 } }),
  ).toBe(4)
})

test('endpoints are typed by operation id', () => {
  expectTypeOf<Endpoints['getGame']['response']>().toEqualTypeOf<SoloGame>()
  expectTypeOf<Endpoints['submitMove']['method']>().toEqualTypeOf<'POST'>()
  expectTypeOf<Endpoints['getSocial']['response']>().toEqualTypeOf<SocialOverview>()
})
