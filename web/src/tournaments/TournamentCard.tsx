import { Link } from 'react-router'
import type { Tournament } from '../contract/rest'
import { countdown, difficultyName, localTime, minutesOf, players } from './format'

export function TournamentCard({
  tournament: t,
  now,
  featured = false,
}: {
  tournament: Tournament
  now: number
  featured?: boolean
}) {
  const starts = Date.parse(t.starts_at)
  const ends = Date.parse(t.ends_at)
  // By the clock as well as by the last answer, which may be a little old.
  const status =
    t.status === 'cancelled' ? 'cancelled' : now >= ends ? 'ended' : now >= starts ? 'running' : 'upcoming'
  const when =
    status === 'running'
      ? `Running, ${countdown(ends - now)} left`
      : status === 'upcoming'
        ? `Starts in ${countdown(starts - now)}`
        : status === 'ended'
          ? 'Ended'
          : 'Cancelled'
  return (
    <Link to={`/tournaments/${t.tournament_id}`} className={featured ? 'card card-daily' : 'card'}>
      {featured && <span className="card-badge">Daily, open to everyone with an account</span>}
      <strong className="card-name">{featured ? 'Daily tournament' : t.name}</strong>
      <span className="card-when">{when}</span>
      <span className="card-facts">
        <time dateTime={t.starts_at}>{localTime(t.starts_at)}</time> · {minutesOf(t)} min ·{' '}
        {difficultyName(t.difficulty)} · {players(t.participant_count)}
      </span>
      {t.joined && <span className="card-joined">You joined</span>}
    </Link>
  )
}
