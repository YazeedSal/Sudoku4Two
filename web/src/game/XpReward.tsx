import type { XpGain, XpPart } from '../contract/rest'
import './xp.css'

const PARTS: Record<XpPart['kind'], string> = {
  solved: 'Solving it',
  repeat: 'Solving it again',
  no_mistakes: 'No mistakes',
  speed: 'Quick first try',
  place: 'Final place',
  won: 'Winning the race',
  raced: 'Racing',
  forfeit: 'The other player stopped',
  coop: 'Solving it together',
  same_partner: 'Many games together today',
}

/** The experience a solved game earned, as the server counted it. */
export function XpReward({ xp }: { xp: XpGain | null }) {
  if (!xp) return null
  const repeat = xp.parts.some((part) => part.kind === 'repeat')
  return (
    <div className="xp">
      <p className="xp-total">+{xp.amount} XP</p>
      <ul className="xp-parts">
        {xp.parts.map((part) => (
          <li key={part.kind}>
            {PARTS[part.kind]} <strong>+{part.xp}</strong>
          </li>
        ))}
      </ul>
      {repeat && (
        <p className="hint">You had solved this one already. New levels earn much more.</p>
      )}
      {xp.level_after > xp.level_before && (
        <p className="level-up">
          <span className="burst" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
            <span />
            <span />
          </span>
          Level up! You reached level {xp.level_after}.
        </p>
      )}
    </div>
  )
}
