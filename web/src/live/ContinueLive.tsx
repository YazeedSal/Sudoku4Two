import { Link } from 'react-router'
import { useSession } from '../session/context'
import { openSeat } from './seats'

/** The live game this browser was last in and has not seen end. */
export function ContinueLive({ className = 'button-link' }: { className?: string }) {
  const { session } = useSession()
  const seat = session.status === 'signed-in' ? openSeat(session.user.user_id) : null
  if (!seat) return null
  const what = seat.mode === 'coop' ? 'co-op game' : seat.mode === 'race' ? 'race' : 'game'
  return (
    <Link to={`/live/${seat.gameId}`} className={className}>
      Back to your {what}
    </Link>
  )
}
