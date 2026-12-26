import type { RoomMode } from '../contract/rest'
import type { Player, Snapshot } from './game'

export const MODE_NAMES: Record<RoomMode, string> = { race: 'Race', coop: 'Co-op' }

export const playerNamed = (snapshot: Snapshot, you: boolean): Player | undefined =>
  snapshot.players.find((player) => (player.player_id === snapshot.info?.you) === you)

export const otherName = (snapshot: Snapshot) =>
  playerNamed(snapshot, false)?.display_name ?? 'Your friend'
