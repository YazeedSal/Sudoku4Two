// Made-up players and answers for the tests of the friends, profile and leaderboard pages.
import type { Friend, PlayerCard, RoomInvite, SocialOverview, Status } from './contract/rest'

export const player = (id: string, name = id): PlayerCard => ({
  public_id: id,
  username: id,
  display_name: name,
  level: 3,
})

export const friend = (
  id: string,
  state: Status['state'] = 'offline',
  difficulty: Status['difficulty'] = null,
  name = id,
): Friend => ({ player: player(id, name), status: { state, difficulty } })

export const invite = (id: string, from = 'Sam'): RoomInvite => ({
  invite_id: id,
  player: player(from.toLowerCase(), from),
  mode: 'race',
  difficulty: 'medium',
  sent_at: '2026-12-26T10:00:00Z',
})

export const overview = (more: Partial<SocialOverview> = {}): SocialOverview => ({
  friends: [],
  incoming: [],
  outgoing: [],
  invites: [],
  ...more,
})
