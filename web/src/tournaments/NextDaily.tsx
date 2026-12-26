import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import type { Tournament } from '../contract/rest'
import { useSession } from '../session/context'
import { listTournaments } from './calls'
import { localTime } from './format'
import { serverNow } from './serverClock'

/** A line on the home page. Only for players already known: looking must not make a guest. */
export function NextDaily() {
  const { session } = useSession()
  const userId = session.status === 'signed-in' ? session.user.user_id : null
  const [daily, setDaily] = useState<Tournament | null>(null)

  useEffect(() => {
    if (!userId) return
    const abort = new AbortController()
    listTournaments(abort.signal).then(
      (list) => {
        const next = list.items.find(
          (t) => t.kind === 'public' && t.status !== 'cancelled' && Date.parse(t.ends_at) > serverNow(),
        )
        setDaily(next ?? null)
      },
      // Only a hint: the home page does without it.
      () => {},
    )
    return () => abort.abort()
  }, [userId])

  if (!userId || !daily) return null
  return (
    <Link to={`/tournaments/${daily.tournament_id}`} className="text-link">
      {Date.parse(daily.starts_at) <= serverNow()
        ? 'The daily tournament is running'
        : `Daily tournament: ${localTime(daily.starts_at)}`}
    </Link>
  )
}
