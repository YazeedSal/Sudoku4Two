import { Link, useSearchParams } from 'react-router'
import { api } from '../api/client'
import { friendlyMessage } from '../api/messages'
import { DATE_LOCALE } from '../dates'
import type { HistoryGame, Me, PlayerStats } from '../contract/rest'
import { DIFFICULTY_NAMES, formatTime } from '../game/format'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { useSession } from '../session/context'
import { LoadFailed } from '../social/LoadFailed'
import { SessionWait } from '../social/SessionState'
import { useLoad } from '../social/useLoad'
import './profile.css'

export const HISTORY_PAGE = 20

export function ProfilePage() {
  const { session } = useSession()
  return (
    <div className="profile">
      <Page title="Profile" heading="Your profile">
        {session.status === 'loading' || session.status === 'unreachable' ? (
          <SessionWait />
        ) : session.status === 'signed-in' ? (
          <Profile key={session.user.user_id} user={session.user} />
        ) : (
          // Looking makes no guest: a visitor who has not played has nothing to show.
          <>
            {session.ended && <p>You were signed out.</p>}
            <p>
              Your level, times and past games appear here once you have played. You do not need an
              account to start.
            </p>
            <Link to="/levels" className="button-link">
              Play
            </Link>
            <div className="links">
              <Link to={withNext('/sign-in', '/profile')}>I already have an account</Link>
            </div>
          </>
        )}
      </Page>
    </div>
  )
}

function Profile({ user }: { user: Me }) {
  const stats = useLoad('stats', (signal) => api('getMyStats', { signal }))

  return (
    <>
      <p className="profile-name">
        <strong>{user.display_name}</strong>
        {user.username && <span> @{user.username}</span>}
      </p>
      {user.is_guest && (
        <div className="notice">
          <p>
            <strong>You are playing as a guest.</strong> Make an account to keep your progress and
            use it on your other devices.
          </p>
          <Link to={withNext('/sign-up', '/profile')} className="button-link">
            Create an account
          </Link>
        </div>
      )}
      <div className="links">
        <Link to="/account">Account settings</Link>
      </div>
      {stats.data ? (
        <Statistics stats={stats.data} />
      ) : stats.error ? (
        <LoadFailed message={friendlyMessage(stats.error)} onRetry={stats.reload} />
      ) : (
        <p role="status">Loading your statistics.</p>
      )}
      <History />
    </>
  )
}

function Statistics({ stats }: { stats: PlayerStats }) {
  const nothing =
    stats.xp === 0 &&
    stats.games_finished + stats.games_failed + stats.games_abandoned === 0 &&
    stats.races_won + stats.races_lost + stats.coop_solved === 0
  return (
    <>
      <section className="panel" aria-labelledby="level-title">
        <h2 id="level-title">Level {stats.level}</h2>
        <progress
          max={stats.level_xp_needed}
          value={stats.level_xp}
          aria-label={`Progress to level ${stats.level + 1}`}
        />
        <p>
          {stats.level_xp} of {stats.level_xp_needed} XP to level {stats.level + 1}
        </p>
        <p className="hint">{stats.xp} XP in total</p>
      </section>
      {nothing && (
        <div className="notice">
          <p>Nothing here yet. Solve your first puzzle to earn XP.</p>
          <Link to="/levels" className="button-link">
            Play
          </Link>
        </div>
      )}
      <section className="panel" aria-labelledby="streak-title">
        <h2 id="streak-title">Day streak</h2>
        <dl className="numbers">
          <div>
            <dt>Now</dt>
            <dd>{days(stats.current_streak)}</dd>
          </div>
          <div>
            <dt>Longest</dt>
            <dd>{days(stats.longest_streak)}</dd>
          </div>
        </dl>
        <p className="hint">Solve a puzzle every day. A new day starts at midnight UTC.</p>
      </section>
      <section className="panel" aria-labelledby="solo-title">
        <h2 id="solo-title">Solo games</h2>
        <table className="solo">
          <thead>
            <tr>
              <th scope="col">
                <span className="visually-hidden">Difficulty</span>
              </th>
              <th scope="col">Solved</th>
              <th scope="col">Levels</th>
              <th scope="col">Best</th>
              <th scope="col">Average</th>
            </tr>
          </thead>
          <tbody>
            {stats.difficulties.map((row) => (
              <tr key={row.difficulty}>
                <th scope="row">{DIFFICULTY_NAMES[row.difficulty]}</th>
                <td>{row.finished}</td>
                <td>{row.levels_completed}</td>
                <td>{time(row.best_time_ms)}</td>
                <td>{time(row.average_time_ms)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="hint">Levels counts each level once; Solved counts every time.</p>
      </section>
      <section className="panel" aria-labelledby="together-title">
        <h2 id="together-title">With others</h2>
        <dl className="numbers">
          <div>
            <dt>Races won</dt>
            <dd>{stats.races_won}</dd>
          </div>
          <div>
            <dt>Races lost</dt>
            <dd>{stats.races_lost}</dd>
          </div>
          <div>
            <dt>Co-op solved</dt>
            <dd>{stats.coop_solved}</dd>
          </div>
        </dl>
      </section>
    </>
  )
}

const days = (n: number) => (n === 1 ? '1 day' : `${n} days`)

const time = (ms: number | null) =>
  ms === null ? (
    <>
      <span aria-hidden="true">–</span>
      <span className="visually-hidden">none</span>
    </>
  ) : (
    formatTime(ms)
  )

const KINDS = { solo: 'Solo', race: 'Race', coop: 'Co-op' }

const OUTCOMES: Record<NonNullable<HistoryGame['outcome']>, string> = {
  won: 'Won',
  lost: 'Lost',
  solved: 'Solved',
  failed: 'Failed',
  gave_up: 'Gave up',
  abandoned: 'Left unfinished',
}

const SOLO_OUTCOMES: Record<HistoryGame['status'], string> = {
  finished: 'Solved',
  failed: 'Failed',
  abandoned: 'Left unfinished',
}

function outcome(game: HistoryGame): string {
  return game.outcome ? OUTCOMES[game.outcome] : SOLO_OUTCOMES[game.status]
}

function History() {
  const [search] = useSearchParams()
  const asked = Number(search.get('page') ?? 1)
  const page = Number.isSafeInteger(asked) && asked > 0 ? asked : 1
  const history = useLoad(`history/${page}`, (signal) =>
    api('listMyGames', { query: { page, page_size: HISTORY_PAGE }, signal }),
  )
  const data = history.data
  const pages = data ? Math.max(1, Math.ceil(data.total / HISTORY_PAGE)) : 1
  const to = (n: number) => (n === 1 ? '/profile' : `/profile?page=${n}`)

  return (
    <section className="panel" aria-labelledby="history-title">
      <h2 id="history-title">Past games</h2>
      {!data ? (
        history.error ? (
          <LoadFailed message={friendlyMessage(history.error)} onRetry={history.reload} />
        ) : (
          <p role="status">Loading your games.</p>
        )
      ) : data.total === 0 ? (
        <p>No finished games yet.</p>
      ) : data.items.length === 0 ? (
        <p>
          <Link to={to(1)} className="text-link">
            There is no such page. Go to the first one.
          </Link>
        </p>
      ) : (
        <ul className="history">
          {data.items.map((game) => (
            <li key={`${game.kind}/${game.game_id}`}>
              <p className="history-what">
                <strong>{KINDS[game.kind]}</strong>, {DIFFICULTY_NAMES[game.difficulty].toLowerCase()}
                {game.number !== null && `, level ${game.number}`}
              </p>
              <p className="history-outcome">{outcome(game)}</p>
              <p className="history-facts">
                <time dateTime={game.ended_at}>
                  {new Date(game.ended_at).toLocaleDateString(DATE_LOCALE, {
                    day: 'numeric',
                    month: 'short',
                    year: 'numeric',
                  })}
                </time>
                {', '}
                {/* The time of an offline game is not known to the server. */}
                {game.offline ? 'played offline' : formatTime(game.elapsed_ms)}
              </p>
              <p className="history-xp">{game.xp === null ? 'No XP' : `+${game.xp} XP`}</p>
            </li>
          ))}
        </ul>
      )}
      {data && data.items.length > 0 && pages > 1 && (
        <nav className="pager" aria-label="Pages of past games">
          {page > 1 ? (
            <Link to={to(page - 1)} className="text-link">
              Newer
            </Link>
          ) : (
            <span />
          )}
          <span>
            Page {page} of {pages}
          </span>
          {page < pages ? (
            <Link to={to(page + 1)} className="text-link">
              Older
            </Link>
          ) : (
            <span />
          )}
        </nav>
      )}
    </section>
  )
}
