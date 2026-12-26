import { useEffect, useSyncExternalStore } from 'react'
import { Link } from 'react-router'
import { useSession } from '../session/context'
import { awayGames, discardOthers, subscribeAway } from './registry'
import './live.css'

/** A game still going on behind another page: what leaving it means, and the way back. */
export function LiveBanner() {
  const games = useSyncExternalStore(subscribeAway, awayGames)
  const { session } = useSession()
  const userId = session.status === 'signed-in' ? session.user.user_id : null
  useEffect(() => {
    if (userId) discardOthers(userId)
  }, [userId])
  const mine = games.filter((game) => game.userId === userId)
  if (mine.length === 0) return null

  return (
    <div className="live-banner" role="status">
      {mine.map(({ gameId, snapshot }) => {
        const race = snapshot.info?.mode === 'race'
        const what = race ? 'race' : 'co-op game'
        const text =
          snapshot.status === 'active'
            ? `Your ${what} is still going.`
            : snapshot.status === 'waiting' || snapshot.status === 'countdown'
              ? `Your ${race ? 'race' : 'co-op'} room is open. You are not ready.`
              : `Your ${what} is over.`
        return (
          <p key={gameId}>
            {text} <Link to={`/live/${gameId}`}>Back to it</Link>
          </p>
        )
      })}
    </div>
  )
}
