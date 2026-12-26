import { Link, useSearchParams } from 'react-router'
import { api } from '../api/client'
import { friendlyMessage } from '../api/messages'
import type { Leaderboard, LeaderboardPeriod, LeaderboardScope, Me } from '../contract/rest'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { useSession } from '../session/context'
import { LoadFailed } from '../social/LoadFailed'
import { SessionWait } from '../social/SessionState'
import { useLoad } from '../social/useLoad'
import { weekEnd } from './week'
import './leaderboard.css'

export function LeaderboardPage() {
  const { session } = useSession()
  return (
    <div className="leaderboard">
      <Page title="Leaderboard">
        {session.status === 'loading' || session.status === 'unreachable' ? (
          <SessionWait />
        ) : session.status === 'signed-in' ? (
          <Board key={session.user.user_id} user={session.user} />
        ) : (
          // The list needs a player, and looking makes none.
          <>
            {session.ended && <p>You were signed out.</p>}
            <p>The leaderboard shows who earned the most XP. Play a puzzle or sign in to see it.</p>
            <Link to="/levels" className="button-link">
              Play
            </Link>
            <div className="links">
              <Link to={withNext('/sign-in', '/leaderboard')}>I already have an account</Link>
              <Link to={withNext('/sign-up', '/leaderboard')}>Create an account</Link>
            </div>
          </>
        )}
      </Page>
    </div>
  )
}

function address(period: LeaderboardPeriod, scope: LeaderboardScope) {
  const search = new URLSearchParams()
  if (period === 'all') search.set('period', 'all')
  if (scope === 'friends') search.set('scope', 'friends')
  return search.size > 0 ? `/leaderboard?${search}` : '/leaderboard'
}

function Board({ user }: { user: Me }) {
  const [search] = useSearchParams()
  const period: LeaderboardPeriod = search.get('period') === 'all' ? 'all' : 'week'
  const asked = search.get('scope') === 'friends'
  // Guests have no friends, and the server refuses to list them.
  const scope: LeaderboardScope = asked && !user.is_guest ? 'friends' : 'everyone'
  const board = useLoad(`${period}/${scope}`, (signal) =>
    api('getLeaderboard', { query: { period, scope }, signal }),
  )

  const choice = (label: string, to: string, chosen: boolean) => (
    <Link to={to} replace aria-current={chosen ? 'true' : undefined}>
      {label}
    </Link>
  )

  return (
    <>
      <nav className="board-choice" aria-label="Time">
        {choice('This week', address('week', scope), period === 'week')}
        {choice('All time', address('all', scope), period === 'all')}
      </nav>
      {!user.is_guest && (
        <nav className="board-choice" aria-label="Players">
          {choice('Everyone', address(period, 'everyone'), scope === 'everyone')}
          {choice('Friends', address(period, 'friends'), scope === 'friends')}
        </nav>
      )}
      {board.data ? (
        <Ranking board={board.data} guest={user.is_guest} />
      ) : board.error ? (
        <LoadFailed message={friendlyMessage(board.error)} onRetry={board.reload} />
      ) : (
        <p role="status">Loading the leaderboard.</p>
      )}
    </>
  )
}

function Ranking({ board, guest }: { board: Leaderboard; guest: boolean }) {
  const { you, items } = board
  const inList = items.some((item) => item.is_you)
  const when = board.period === 'week' ? ' this week' : ''
  return (
    <>
      {board.week_starts_at && <p className="hint">This week ends {weekEnd(board.week_starts_at)}.</p>}
      {guest && (
        <div className="notice">
          <p>
            {you.rank === null
              ? `You have no XP${when} yet.`
              : `With ${you.xp} XP you would be number ${you.rank}.`}{' '}
            Guests are not listed. Make an account to appear here; your progress is kept.
          </p>
          <Link to={withNext('/sign-up', '/leaderboard')} className="button-link">
            Create an account
          </Link>
        </div>
      )}
      {items.length === 0 ? (
        <p>Nobody has earned XP{when} yet.</p>
      ) : (
        <table className="ranking">
          <caption className="visually-hidden">Players by XP</caption>
          <thead>
            <tr>
              <th scope="col">Place</th>
              <th scope="col">Player</th>
              <th scope="col">XP</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.player.public_id} className={item.is_you ? 'you' : undefined}>
                <td>{item.rank}</td>
                <th scope="row">
                  {item.player.display_name}
                  {item.is_you && ' (you)'}
                  <span>
                    @{item.player.username}, level {item.player.level}
                  </span>
                </th>
                <td>{item.xp}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {!guest && !inList && (
        <p className="own you">
          {you.rank === null
            ? `You have no XP${when} yet. Solve a puzzle to get a place.`
            : `Your place: ${you.rank}, with ${you.xp} XP.`}
        </p>
      )}
      {board.scope === 'friends' && items.every((item) => item.is_you) && (
        <p>
          <Link to="/friends" className="text-link">
            Add friends to compare with them
          </Link>
        </p>
      )}
    </>
  )
}
