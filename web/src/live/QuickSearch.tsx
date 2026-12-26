/**
 * Waiting for a stranger. While this is on screen the server is asked every few seconds,
 * which keeps the player in the queue; leaving it cancels.
 */
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { api, ApiError } from '../api/client'
import { friendlyMessage } from '../api/messages'
import type { Difficulty, RoomMode } from '../contract/rest'
import { DIFFICULTY_NAMES, formatTime } from '../game/format'
import { newMoveId } from '../game/line'
import { Page } from '../layout/Page'
import { useSession } from '../session/context'
import { MODE_NAMES } from './names'
import { rememberSeat } from './seats'
import { useNow } from './useNow'

export const POLL_MS = 2_000
/** After this long, something else is offered too. */
export const OFFER_AFTER_MS = 20_000
/** Then it stops by itself: a forgotten tab must not stay in the queue. */
export const GIVE_UP_MS = 5 * 60_000

export interface Wanted {
  mode: RoomMode
  difficulty: Difficulty
  /** Searching again because the last match did not start. */
  again?: boolean
}

type Ending = 'elsewhere' | 'nobody' | 'refused'

/** Sent while the page is going away, when an ordinary request would be dropped. */
function cancelOnExit(searchId: string) {
  void fetch('/api/match/cancel', {
    method: 'POST',
    credentials: 'same-origin',
    keepalive: true,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ search_id: searchId }),
  })?.catch(() => {})
}

interface Props {
  wanted: Wanted
  onCancel: () => void
  onChange: (wanted: Wanted) => void
}

export function QuickSearch(props: Props) {
  const [attempt, setAttempt] = useState(0)
  const { mode, difficulty } = props.wanted
  // Every search starts afresh.
  return (
    <Search
      key={`${mode}/${difficulty}/${attempt}`}
      {...props}
      onRetry={() => setAttempt(attempt + 1)}
    />
  )
}

function Search({ wanted, onCancel, onChange, onRetry }: Props & { onRetry: () => void }) {
  const { mode, difficulty, again } = wanted
  const { ensurePlayer } = useSession()
  const navigate = useNavigate()
  const [started] = useState(Date.now)
  const [elsewhere, setElsewhere] = useState<Difficulty[]>([])
  const [problem, setProblem] = useState<string | null>(null)
  const [ending, setEnding] = useState<Ending | null>(null)
  const cancel = useRef<HTMLButtonElement>(null)
  const now = useNow(ending === null)
  const waited = Math.max(0, now - started)
  const offering = waited >= OFFER_AFTER_MS && ending === null

  useEffect(() => cancel.current?.focus({ preventScroll: true }), [])

  useEffect(() => {
    const searchId = newMoveId()
    const abort = new AbortController()
    const since = Date.now()
    // Whether the server may still have this search.
    let waiting = false
    let timer: ReturnType<typeof setTimeout> | undefined

    const next = (ms: number) => {
      timer = setTimeout(() => void ask(), ms)
    }
    const stop = (why: Ending, text: string | null = null) => {
      setProblem(text)
      setEnding(why)
    }

    async function ask() {
      if (Date.now() - since >= GIVE_UP_MS) {
        waiting = false
        void api('cancelQuickMatch', { body: { search_id: searchId } }).catch(() => {})
        return stop('nobody')
      }
      try {
        const player = await ensurePlayer()
        abort.signal.throwIfAborted()
        waiting = true
        const found = await api('pollQuickMatch', {
          body: { search_id: searchId, mode, difficulty },
          signal: abort.signal,
        })
        if (found.status === 'matched' && found.game_id) {
          waiting = false
          rememberSeat(player.user_id, found.game_id, { mode })
          navigate(`/live/${found.game_id}`)
          return
        }
        if (found.status === 'stopped') {
          waiting = false
          return stop('elsewhere')
        }
        setElsewhere(found.elsewhere)
        setProblem(null)
        next(POLL_MS)
      } catch (failure) {
        if (abort.signal.aborted) return
        const error = failure instanceof ApiError ? failure : null
        if (error && ['unauthorized', 'forbidden', 'validation_error'].includes(error.code)) {
          return stop('refused', friendlyMessage(error))
        }
        setProblem(friendlyMessage(failure))
        next(error?.retryAfter ? error.retryAfter * 1000 : 2 * POLL_MS)
      }
    }
    void ask()

    const leaving = () => {
      if (waiting) cancelOnExit(searchId)
    }
    window.addEventListener('pagehide', leaving)
    return () => {
      window.removeEventListener('pagehide', leaving)
      clearTimeout(timer)
      abort.abort()
      if (waiting) void api('cancelQuickMatch', { body: { search_id: searchId } }).catch(() => {})
    }
    // ensurePlayer and navigate do not change what is searched for.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, difficulty])

  const what = `${MODE_NAMES[mode]}, ${DIFFICULTY_NAMES[difficulty].toLowerCase()}`
  const others = (
    <>
      {elsewhere.map((other) => (
        <button
          type="button"
          key={other}
          onClick={() => onChange({ mode, difficulty: other })}
        >
          Play {DIFFICULTY_NAMES[other].toLowerCase()} instead
        </button>
      ))}
    </>
  )

  return (
    <div className="together searching">
      <Page title="Quick match" heading={ending ? 'Quick match' : 'Looking for a player'}>
        <p className="search-what">{what}</p>
        {ending === null ? (
          <>
            {again && <p>The other player did not show up.</p>}
            <div className="search-dots" aria-hidden="true">
              <span />
              <span />
              <span />
            </div>
            <p className="search-time" role="timer" aria-label="Waited">
              {formatTime(waited)}
            </p>
          </>
        ) : (
          <p role="alert">
            {ending === 'nobody'
              ? 'Nobody came this time.'
              : ending === 'elsewhere'
                ? 'You are searching in another tab now.'
                : problem}
          </p>
        )}
        <p role="status" className="status">
          {ending
            ? ''
            : (problem ??
              (offering
                ? elsewhere.length > 0
                  ? 'Nobody yet. Somebody is waiting for another level:'
                  : 'Nobody yet. You can keep waiting, or play on your own.'
                : ''))}
        </p>
        {offering && (
          <div className="search-offers">
            {others}
            <Link to={`/levels/${difficulty}`} className="text-link">
              Play {DIFFICULTY_NAMES[difficulty].toLowerCase()} levels alone
            </Link>
          </div>
        )}
        <div className="search-actions">
          {ending && (
            <button
              type="button"
              className="button-primary"
              onClick={onRetry}
            >
              Search again
            </button>
          )}
          <button type="button" ref={cancel} onClick={onCancel}>
            {ending ? 'Back' : 'Cancel'}
          </button>
        </div>
      </Page>
    </div>
  )
}
