import { Link, useLocation } from 'react-router'
import type { XpGain, XpPart } from '../contract/rest'
import { withNext } from '../safePath'
import { useSession } from '../session/context'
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
export function XpReward({
  xp,
  repeatHint = 'You had solved this one already. New levels earn much more.',
}: {
  xp: XpGain | null
  /** Why a puzzle solved before earned little. The default speaks of solo levels. */
  repeatHint?: string
}) {
  const { session } = useSession()
  const { pathname } = useLocation()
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
        <p className="hint">{repeatHint}</p>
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
      {session.status === 'signed-in' && session.user.is_guest && (
        <p className="hint">
          You play as a guest, on this browser only.{' '}
          <Link to={withNext('/sign-up', pathname)}>Create an account</Link> to keep your XP and get
          on the leaderboard.
        </p>
      )}
    </div>
  )
}
