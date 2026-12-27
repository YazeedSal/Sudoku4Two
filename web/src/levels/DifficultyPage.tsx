import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { api } from '../api/client'
import { friendlyMessage } from '../api/messages'
import type { Difficulty, LevelPage, LevelSummary } from '../contract/rest'
import { DIFFICULTIES, DIFFICULTY_NAMES, formatTime } from '../game/format'
import { ShowMistakesToggle } from '../game/ShowMistakesToggle'
import { startLevel } from '../game/startLevel'
import { Page } from '../layout/Page'
import { useOffline } from '../net/connection'
import { NotFoundPage } from '../pages/NotFoundPage'
import { useSession } from '../session/context'
import './levels.css'

export const PAGE_SIZE = 20

function label(level: LevelSummary): string {
  const parts = [`Level ${level.number}`]
  if (level.completed) parts.push('completed')
  if (level.best_time_ms !== null) parts.push(`best time ${formatTime(level.best_time_ms)}`)
  if (level.active_game_id) parts.push('continue')
  return parts.join(', ')
}

function Level({
  level,
  disabled,
  onPlay,
}: {
  level: LevelSummary
  disabled: boolean
  onPlay: () => void
}) {
  const classes = ['level', level.completed && 'level-done', level.active_game_id && 'level-open']
  return (
    <li>
      <button
        type="button"
        className={classes.filter(Boolean).join(' ')}
        aria-label={label(level)}
        disabled={disabled}
        onClick={onPlay}
      >
        <span className="level-number">{level.number}</span>
        <span className="level-state">
          {level.active_game_id ? (
            'Continue'
          ) : level.completed ? (
            <>
              <svg className="tick" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                <path d="M4 12l5 5L20 6" />
              </svg>
              {level.best_time_ms !== null && formatTime(level.best_time_ms)}
            </>
          ) : null}
        </span>
      </button>
    </li>
  )
}

function Levels({ difficulty, page }: { difficulty: Difficulty; page: number }) {
  const navigate = useNavigate()
  const [data, setData] = useState<LevelPage | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [startError, setStartError] = useState<unknown>(null)
  const [starting, setStarting] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const abort = new AbortController()
    api('listLevels', {
      query: { difficulty, page, page_size: PAGE_SIZE },
      signal: abort.signal,
    }).then(setData, (failure: unknown) => {
      if (!abort.signal.aborted) setError(failure)
    })
    return () => abort.abort()
  }, [difficulty, page, attempt])

  async function play(level: LevelSummary) {
    if (level.active_game_id) {
      navigate(`/play/${level.active_game_id}`)
      return
    }
    setStarting(true)
    setStartError(null)
    try {
      const game = await startLevel(level.level_id)
      navigate(`/play/${game.game_id}`)
    } catch (failure) {
      setStartError(failure)
      setStarting(false)
    }
  }

  if (error !== null) {
    return (
      <>
        <p role="alert">{friendlyMessage(error)}</p>
        <button
          type="button"
          onClick={() => {
            setError(null)
            setAttempt((n) => n + 1)
          }}
        >
          Try again
        </button>
      </>
    )
  }
  if (!data) return <p role="status">Loading levels.</p>

  const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE))
  const to = (n: number) => (n === 1 ? `/levels/${difficulty}` : `/levels/${difficulty}?page=${n}`)

  return (
    <>
      {startError !== null && <p role="alert">{friendlyMessage(startError)}</p>}
      {data.items.length === 0 ? (
        <p>
          {data.total === 0 ? (
            'There are no levels here yet.'
          ) : (
            <Link to={to(1)} className="text-link">
              There is no such page. Go to the first one.
            </Link>
          )}
        </p>
      ) : (
        <ul className="level-grid" aria-label={`${DIFFICULTY_NAMES[difficulty]} levels`}>
          {data.items.map((level) => (
            <Level
              key={level.level_id}
              level={level}
              disabled={starting}
              onPlay={() => void play(level)}
            />
          ))}
        </ul>
      )}
      {pages > 1 && (
        <nav className="pager" aria-label="Pages">
          {page > 1 ? (
            <Link to={to(page - 1)} state={{ play: true }} className="text-link">
              Previous
            </Link>
          ) : (
            <span />
          )}
          <span>
            Page {page} of {pages}
          </span>
          {page < pages ? (
            <Link to={to(page + 1)} state={{ play: true }} className="text-link">
              Next
            </Link>
          ) : (
            <span />
          )}
        </nav>
      )}
    </>
  )
}

/**
 * The list needs a player. It is made when someone chose a difficulty, not when a link to
 * this page is merely opened.
 */
function NeedsPlayer({ difficulty }: { difficulty: Difficulty }) {
  const { session, ensurePlayer } = useSession()
  const { state } = useLocation()
  const [error, setError] = useState<unknown>(null)
  const ended = session.status === 'none' && session.ended
  const chosen = Boolean((state as { play?: boolean } | null)?.play) && !ended

  const start = () => {
    setError(null)
    ensurePlayer().catch(setError)
  }

  const none = session.status === 'none'
  useEffect(() => {
    if (chosen && none) ensurePlayer().catch(setError)
  }, [chosen, none, ensurePlayer])

  if (session.status === 'loading' || (chosen && none && error === null)) {
    return <p role="status">Loading levels.</p>
  }
  return (
    <>
      {ended && <p>You were signed out.</p>}
      {error !== null && <p role="alert">{friendlyMessage(error)}</p>}
      {session.status === 'unreachable' && error === null && (
        <p role="alert">We cannot reach the server.</p>
      )}
      <button type="button" className="primary" onClick={start}>
        Show {DIFFICULTY_NAMES[difficulty].toLowerCase()} levels
      </button>
      <p className="hint">You play as a guest until you make an account.</p>
    </>
  )
}

export function DifficultyPage() {
  const { difficulty: name } = useParams()
  const [search] = useSearchParams()
  const { session } = useSession()
  const offline = useOffline()
  /** A list already on screen stays; one asked for without a connection is not asked. */
  const [listed, setListed] = useState(false)
  if (!listed && !offline && session.status === 'signed-in') setListed(true)
  const difficulty = DIFFICULTIES.find((d) => d === name)
  if (!difficulty) return <NotFoundPage />
  const asked = Number(search.get('page') ?? 1)
  const page = Number.isSafeInteger(asked) && asked > 0 ? asked : 1
  const title = `${DIFFICULTY_NAMES[difficulty]} levels`

  return (
    <div className="levels">
      <Page title={title}>
        <nav className="switcher" aria-label="Difficulty">
          {DIFFICULTIES.map((other) => (
            <Link
              key={other}
              to={`/levels/${other}`}
              state={{ play: true }}
              aria-current={other === difficulty ? 'page' : undefined}
            >
              {DIFFICULTY_NAMES[other]}
            </Link>
          ))}
        </nav>
        {offline && !listed ? (
          <>
            <p role="status">
              You are offline. The levels come back by themselves with the connection.
            </p>
            <Link to="/offline" className="button-link">
              Play downloaded levels
            </Link>
          </>
        ) : session.status === 'signed-in' ? (
          <>
            <Levels
              key={`${session.user.user_id}/${difficulty}/${page}`}
              difficulty={difficulty}
              page={page}
            />
            <ShowMistakesToggle />
          </>
        ) : (
          <NeedsPlayer difficulty={difficulty} />
        )}
      </Page>
    </div>
  )
}
