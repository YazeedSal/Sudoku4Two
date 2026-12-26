import { Link, useParams } from 'react-router'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { tournamentMessage } from './messages'
import { PlayerGate } from './PlayerGate'
import { PlayView } from './PlayView'
import { useLoadedPlay } from './usePlay'
import '../game/play.css'
import '../pages/pages.css'
import './tournaments.css'

function Game({ userId, tournamentId }: { userId: string; tournamentId: string }) {
  const loading = useLoadedPlay(userId, tournamentId)
  if (loading.status === 'ready') return <PlayView sync={loading.sync} />
  return (
    <Page title="Tournament">
      {loading.status === 'loading' ? (
        <p role="status">Loading your puzzle.</p>
      ) : (
        <>
          <p role="alert">{tournamentMessage(loading.error, 'play')}</p>
          <button type="button" onClick={loading.retry}>
            Try again
          </button>
          <Link to={`/tournaments/${tournamentId}`} className="text-link">
            Go to the tournament
          </Link>
        </>
      )}
    </Page>
  )
}

export function PlayTournamentPage() {
  const { tournamentId = '' } = useParams()
  const here = `/tournaments/${tournamentId}/play`
  return (
    <div className="cups">
      <PlayerGate
        title="Tournament"
        signedOut={(ended) => (
          <Page title={ended ? 'You were signed out' : 'Sign in to play'}>
            <p>A tournament can only be played by those who joined it.</p>
            <Link to={withNext('/sign-in', here)} className="button-link">
              Sign in
            </Link>
          </Page>
        )}
      >
        {(user) => (
          <Game
            key={`${user.user_id}/${tournamentId}`}
            userId={user.user_id}
            tournamentId={tournamentId}
          />
        )}
      </PlayerGate>
    </div>
  )
}
