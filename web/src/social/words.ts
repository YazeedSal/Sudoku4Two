import type { Friend, PresenceState, RoomInvite, Status } from '../contract/rest'
import { DIFFICULTY_NAMES } from '../game/format'

export function statusText({ state, difficulty }: Status): string {
  const level = difficulty ? ` (${DIFFICULTY_NAMES[difficulty].toLowerCase()})` : ''
  switch (state) {
    case 'online':
      return 'Online'
    case 'solo':
      return `Playing solo${level}`
    case 'race':
      return `In a race${level}`
    case 'coop':
      return `In co-op${level}`
    case 'waiting':
      return `Waiting in a room${level}`
    case 'offline':
      return 'Offline'
  }
}

// Those most likely to say yes come first.
const ORDER: Record<PresenceState, number> = {
  online: 0,
  waiting: 1,
  solo: 2,
  race: 3,
  coop: 4,
  offline: 5,
}

export function sortFriends(friends: Friend[]): Friend[] {
  return [...friends].sort(
    (a, b) =>
      ORDER[a.status.state] - ORDER[b.status.state] ||
      a.player.display_name.localeCompare(b.player.display_name) ||
      a.player.username.localeCompare(b.player.username),
  )
}

export function inviteText({ player, mode, difficulty }: RoomInvite): string {
  const game = mode === 'race' ? 'a race' : 'a co-op game'
  return `${player.display_name} invites you to ${game}, ${DIFFICULTY_NAMES[difficulty].toLowerCase()}.`
}
