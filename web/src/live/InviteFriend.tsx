import type { Id } from '../contract/rest'
import { InviteFriends } from '../social/InviteFriends'

/** "Invite a friend" in the waiting room, shown while a seat is free. */
export function InviteFriend({ gameId }: { gameId: Id }) {
  return <InviteFriends gameId={gameId} />
}
