import { Link, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { friendlyMessage } from '../api/messages'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { useSession } from '../session/context'
import { GameView } from './GameView'
import { forgetGame } from './lastGame'
import { useLoadedGame } from './useSoloGame'
import './play.css'

function Missing({ gameId }: { gameId: string }) {
  forgetGame(gameId)
  return (
    <Page title="Game not found">
      <p>There is no game of yours at this address.</p>
      <p>
        <Link to="/levels" className="text-link">
          Go to the levels
        </Link>
      </p>
    </Page>
  )
}

function Game({ userId, gameId }: { userId: string; gameId: string }) {
  const loading = useLoadedGame(userId, gameId)
  if (loading.status === 'ready') {
    return <GameView userId={userId} sync={loading.sync} facts={loading.facts} />
  }
  if (loading.status === 'loading') {
    return (
      <Page title="Your game">
        <p role="status">Loading your game.</p>
      </Page>
    )
  }
  if (loading.error instanceof ApiError && loading.error.code === 'not_found') {
    return <Missing gameId={gameId} />
  }
  return (
    <Page title="Your game">
      <p role="alert">{friendlyMessage(loading.error)}</p>
      <button type="button" onClick={loading.retry}>
        Try again
      </button>
    </Page>
  )
}

export function PlayPage() {
  const { gameId = '' } = useParams()
  const { session, refresh } = useSession()

  if (session.status === 'signed-in') {
    const { user_id } = session.user
    return <Game key={`${user_id}/${gameId}`} userId={user_id} gameId={gameId} />
  }
  if (session.status === 'loading') {
    return (
      <Page title="Your game">
        <p role="status">Loading your game.</p>
      </Page>
    )
  }
  if (session.status === 'unreachable') {
    return (
      <Page title="Your game">
        <p role="alert">{friendlyMessage(new ApiError('network_error', ''))}</p>
        <button type="button" onClick={() => void refresh()}>
          Try again
        </button>
      </Page>
    )
  }
  return (
    <Page title={session.ended ? 'You were signed out' : 'Sign in to see this game'}>
      <p>A game can only be opened by the player it belongs to.</p>
      <p>
        <Link to={withNext('/sign-in', `/play/${gameId}`)} className="button-link">
          Sign in
        </Link>
      </p>
      <p>
        <Link to="/levels" className="text-link">
          Go to the levels
        </Link>
      </p>
    </Page>
  )
}
