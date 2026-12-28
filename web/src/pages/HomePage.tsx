import { Link } from 'react-router'
import { DIFFICULTY_NAMES } from '../game/format'
import { lastGame } from '../game/lastGame'
import { Page } from '../layout/Page'
import { ContinueLive } from '../live/ContinueLive'
import { InstallCard } from '../pwa/InstallCard'
import { useSession } from '../session/context'
import { NextDaily } from '../tournaments/NextDaily'

/** The game left unfinished in this browser, for the player who left it. */
function Continue() {
  const { session } = useSession()
  const game = session.status === 'signed-in' ? lastGame(session.user.user_id) : null
  if (!game) return null
  const name = DIFFICULTY_NAMES[game.difficulty]
  return (
    <Link to={`/play/${game.gameId}`} className="button-link">
      Continue {name?.toLowerCase()} {game.number === null ? 'game' : `level ${game.number}`}
    </Link>
  )
}

const MODES = [
  { to: '/levels', name: 'Solo', about: 'Levels from easy to expert, at your own pace.' },
  { to: '/together?mode=race', name: 'Race', about: 'Same puzzle, two boards. First to solve it wins.' },
  { to: '/together?mode=coop', name: 'Co-op', about: 'One board, solved together with a friend.' },
  { to: '/tournaments', name: 'Tournaments', about: 'Most puzzles solved in an hour wins. Needs an account.' },
]

export function HomePage() {
  return (
    <div className="home">
      <Page title="Home" heading="Sudoku for one, or for two" documentTitle={null}>
        <div className="tiles" aria-hidden="true">
          <span className="tile-mine">5</span>
          <span />
          <span>3</span>
          <span />
          <span className="tile-chosen">4</span>
          <span />
          <span>8</span>
          <span />
          <span className="tile-theirs">2</span>
        </div>
        <p>Fill the grid so every row, column and box holds 1 to 9. No account needed to play.</p>
        <div className="home-actions">
          <Continue />
          <ContinueLive />
        </div>
        <ul className="modes">
          {MODES.map(({ to, name, about }) => (
            <li key={to}>
              <Link to={to}>
                <strong>{name}</strong>
                <span>{about}</span>
              </Link>
            </li>
          ))}
        </ul>
        <div className="home-actions">
          <NextDaily />
          <Link to="/offline" className="text-link">
            Play offline
          </Link>
          <InstallCard />
        </div>
      </Page>
    </div>
  )
}
