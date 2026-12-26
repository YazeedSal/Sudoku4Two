import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError } from '../api/client'
import { friendlyMessage } from '../api/messages'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { useSession } from '../session/context'
import { announcement } from './announce'
import { ReactionNews } from './Reactions'
import { Duel } from './Duel'
import type { LiveGame, Snapshot } from './game'
import type { Stop } from './link'
import { discard, hold, show } from './registry'
import { forgetSeat, knowsSeat, rememberSeat } from './seats'
import { WaitingRoom } from './WaitingRoom'
import './live.css'

const STOPPED: Record<Exclude<Stop, 'left' | 'closed'>, [title: string, text: string, again: string | null]> =
  {
    'signed-out': ['You were signed out', 'Sign in again to carry on.', null],
    full: ['This room is full', 'Two players are in it already.', null],
    'not-found': [
      'Game not available',
      'It may be over, closed, or started without you.',
      null,
    ],
    replaced: [
      'Playing somewhere else',
      'This game was opened in another tab or on another device.',
      'Play here instead',
    ],
    'too-many': [
      'Too many connections',
      'Close other tabs of this site, wait a moment, then try again.',
      'Try again',
    ],
    broken: ['Something went wrong', 'The connection had to be closed.', 'Try again'],
    refused: ['Connection refused', 'Reload the page, or try again.', 'Try again'],
  }

function Stopped({
  game,
  stopped,
}: {
  game: LiveGame
  stopped: Exclude<Stop, 'left' | 'closed'>
}) {
  const [title, text, again] = STOPPED[stopped]
  return (
    <Page title={title}>
      <p role="alert">{text}</p>
      {again && (
        <button type="button" className="button-primary" onClick={game.restart}>
          {again}
        </button>
      )}
      <p>
        <Link to="/together" className="text-link">
          Play together
        </Link>
      </p>
    </Page>
  )
}

/** A quick match that did not start. Who was there searches again at once. */
function Closed({ game, snapshot, userId }: { game: LiveGame; snapshot: Snapshot; userId: string }) {
  const navigate = useNavigate()
  const { info, closed } = snapshot
  const mine = closed === 'you_missing'

  const searchAgain = useCallback(
    (again: boolean) => {
      discard(userId, game.gameId)
      const quick = info && { mode: info.mode, difficulty: info.difficulty, again }
      navigate('/together', { replace: true, state: quick && { quick } })
    },
    [game, info, navigate, userId],
  )

  useEffect(() => {
    forgetSeat(userId, game.gameId)
    if (!mine) searchAgain(true)
  }, [game, mine, searchAgain, userId])

  if (!mine) return null
  return (
    <Page title="The match was called off">
      <p role="alert">You were not ready in time.</p>
      <button type="button" className="button-primary" onClick={() => searchAgain(false)}>
        Search again
      </button>
      <p>
        <Link to="/together" className="text-link">
          Play together
        </Link>
      </p>
    </Page>
  )
}

/** After `leave`: a co-op game can be joined again, everything else is done with. */
function Left({ game, snapshot, userId }: { game: LiveGame; snapshot: Snapshot; userId: string }) {
  const navigate = useNavigate()
  const canReturn = snapshot.info?.mode === 'coop' && snapshot.status === 'active'

  useEffect(() => {
    if (canReturn) return
    forgetSeat(userId, game.gameId)
    discard(userId, game.gameId)
    navigate('/together', { replace: true })
  }, [canReturn, game, navigate, userId])

  if (!canReturn) return null
  return (
    <Page title="You left the game">
      <p role="status">Your partner can finish it alone. You can come back until it ends.</p>
      <button type="button" className="button-primary" onClick={game.restart}>
        Join again
      </button>
      <p>
        <Link to="/together" className="text-link">
          Play together
        </Link>
      </p>
    </Page>
  )
}

function Connected({ game, userId }: { game: LiveGame; userId: string }) {
  const snapshot = useSyncExternalStore(game.subscribe, game.get)
  const { refresh } = useSession()
  const { info, status, stopped } = snapshot
  const over = status === 'finished' || status === 'abandoned'

  useEffect(() => show(userId, game.gameId), [userId, game])

  useEffect(() => {
    if (info) rememberSeat(userId, game.gameId, { mode: info.mode, over })
  }, [userId, game, info, over])

  useEffect(() => {
    // The header and every other page should know too.
    if (stopped === 'signed-out') void refresh()
    if (stopped === 'not-found' || stopped === 'full') forgetSeat(userId, game.gameId)
  }, [stopped, refresh, userId, game])

  let body
  if (stopped === 'left') body = <Left game={game} snapshot={snapshot} userId={userId} />
  else if (stopped === 'closed') {
    body = <Closed game={game} snapshot={snapshot} userId={userId} />
  } else if (stopped) body = <Stopped game={game} stopped={stopped} />
  else if (!info || !status) {
    body = (
      <Page title="Your game">
        <p role="status">
          {snapshot.link === 'retrying' ? 'We cannot reach the game. Trying again.' : 'Connecting.'}
        </p>
        {snapshot.link === 'retrying' && (
          <button type="button" onClick={game.retryNow}>
            Try now
          </button>
        )}
      </Page>
    )
  } else if (status === 'waiting' || status === 'countdown') {
    body = <WaitingRoom game={game} snapshot={snapshot} />
  } else {
    body = <Duel game={game} snapshot={snapshot} userId={userId} />
  }

  return (
    <>
      {/* Stays while the views change, so that each event is read once. */}
      <p className="visually-hidden" role="status" aria-label="Game events">
        {announcement(snapshot)}
      </p>
      <ReactionNews snapshot={snapshot} />
      {body}
    </>
  )
}

function Held({ userId, gameId }: { userId: string; gameId: string }) {
  // Asking again gives the same game, so it may be done while rendering.
  const [game] = useState(() => hold(userId, gameId))
  return <Connected game={game} userId={userId} />
}

/** Connecting to a waiting room takes a seat, so an address alone does not do it. */
function Gate({ userId, gameId }: { userId: string; gameId: string }) {
  const [known, setKnown] = useState(() => knowsSeat(userId, gameId))
  if (known) return <Held userId={userId} gameId={gameId} />
  return (
    <Page title="Join this game?">
      <p>You have not played this game in this browser.</p>
      <button
        type="button"
        className="button-primary"
        onClick={() => {
          rememberSeat(userId, gameId)
          setKnown(true)
        }}
      >
        Join game
      </button>
    </Page>
  )
}

export function LivePage() {
  const { gameId = '' } = useParams()
  const { session, refresh } = useSession()

  if (session.status === 'signed-in') {
    const { user_id } = session.user
    return <Gate key={`${user_id}/${gameId}`} userId={user_id} gameId={gameId} />
  }
  if (session.status === 'loading') {
    return (
      <Page title="Your game">
        <p role="status">Connecting.</p>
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
      <p>A game can only be opened by its players. Were you invited? Use the invite link.</p>
      <p>
        <Link to={withNext('/sign-in', `/live/${gameId}`)} className="button-link">
          Sign in
        </Link>
      </p>
      <p>
        <Link to="/together" className="text-link">
          Play together
        </Link>
      </p>
    </Page>
  )
}
