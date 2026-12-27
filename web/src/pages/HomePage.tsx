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
        <p>Fill the grid so every row, column and box holds 1 to 9. No account needed.</p>
        <div className="home-actions">
          <Continue />
          <Link to="/levels" className="button-link">
            Play
          </Link>
          <ContinueLive />
          <Link to="/together" className="button-link">
            Play together
          </Link>
          <Link to="/practice" className="text-link">
            Play a practice puzzle
          </Link>
          <Link to="/offline" className="text-link">
            Play offline
          </Link>
          <NextDaily />
          <InstallCard />
        </div>
      </Page>
    </div>
  )
}
