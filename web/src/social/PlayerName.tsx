import type { PlayerCard } from '../contract/rest'

export function PlayerName({ player }: { player: PlayerCard }) {
  return (
    <p className="player-name">
      <strong>{player.display_name}</strong>{' '}
      <span className="player-facts">
        @{player.username}, level {player.level}
      </span>
    </p>
  )
}
