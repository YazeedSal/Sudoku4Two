import { createContext, useContext } from 'react'
import type { Id, RoomInvite, SocialOverview } from '../contract/rest'

export interface Social {
  /** The signed-in account. Null for visitors and guests: nothing is asked for them. */
  userId: Id | null
  /** What the latest answer said. Kept when a later request fails. */
  data: SocialOverview | null
  /** Why the latest request failed, or null. */
  error: unknown
  /** Asks again now, for example after changing something. */
  refresh: () => Promise<void>
  /** Invites that were not joined or put aside yet. */
  pending: RoomInvite[]
  /** Stops showing an invite in the notice. */
  handle: (inviteId: Id) => void
  /** Said once to screen readers when a new invite arrives. */
  announcement: string
}

export const SocialContext = createContext<Social | null>(null)

export function useSocial(): Social {
  const social = useContext(SocialContext)
  if (!social) throw new Error('useSocial needs a SocialProvider')
  return social
}
