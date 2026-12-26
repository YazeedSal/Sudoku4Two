import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import type { Tournament } from '../contract/rest'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { useSession } from '../session/context'
import { findByCode, joinTournament } from './calls'
import { CODE_ERROR, normaliseCode } from './code'
import { CodeForm } from './CodeForm'
import { countdown, difficultyName, localTime, minutesOf, players } from './format'
import { tournamentMessage } from './messages'
import { useServerNow } from './useServerNow'
import './tournaments.css'

function Found({ code }: { code: string }) {
  const navigate = useNavigate()
  const now = useServerNow(1000)
  const [t, setT] = useState<Tournament | null>(null)
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    const abort = new AbortController()
    findByCode(code, abort.signal).then(
      (found) => setT(found),
      (error: unknown) => {
        if (!abort.signal.aborted) setFailure(tournamentMessage(error))
      },
    )
    return () => {
      mounted.current = false
      abort.abort()
    }
  }, [code, attempt])

  async function join(found: Tournament) {
    setBusy(true)
    setFailure('')
    try {
      await joinTournament(found.tournament_id, code)
      if (mounted.current) navigate(`/tournaments/${found.tournament_id}`)
    } catch (error) {
      if (!mounted.current) return
      setFailure(tournamentMessage(error, 'join'))
      setBusy(false)
    }
  }

  if (!t) {
    return (
      <>
        {failure ? (
          <>
            <p role="alert">{failure}</p>
            <button
              type="button"
              onClick={() => {
                setFailure('')
                setAttempt((n) => n + 1)
              }}
            >
              Try again
            </button>
            <CodeForm />
          </>
        ) : (
          <p role="status">Looking for the tournament.</p>
        )}
      </>
    )
  }

  const starts = Date.parse(t.starts_at)
  const canJoin = t.status !== 'cancelled' && now < Date.parse(t.join_closes_at)
  return (
    <>
      <h2 className="invite-name">{t.name}</h2>
      <p className="facts">
        {difficultyName(t.difficulty)} · {minutesOf(t)} minutes ·{' '}
        <time dateTime={t.starts_at}>{localTime(t.starts_at)}</time> ·{' '}
        {players(t.participant_count)}
      </p>
      <p className="big-time">
        {now < starts
          ? `Starts in ${countdown(starts - now)}`
          : now < Date.parse(t.ends_at)
            ? `Running, ${countdown(Date.parse(t.ends_at) - now)} left`
            : 'It has ended.'}
      </p>
      <div className="actions">
        {t.joined ? (
          <Link to={`/tournaments/${t.tournament_id}`} className="button-link">
            You are in. Go to it
          </Link>
        ) : canJoin ? (
          <button type="button" className="button-primary" disabled={busy} onClick={() => void join(t)}>
            {busy ? 'Joining…' : 'Join this tournament'}
          </button>
        ) : (
          <p>It is too late to join.</p>
        )}
      </div>
      <p className="form-error" role="alert">
        {failure}
      </p>
    </>
  )
}

export function JoinPage() {
  const { code: typed = '' } = useParams()
  const code = normaliseCode(typed)
  const { session, ensurePlayer } = useSession()
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const here = `/tournaments/join/${code}`

  async function asGuest() {
    setBusy(true)
    setFailure('')
    try {
      await ensurePlayer()
    } catch (error) {
      setFailure(tournamentMessage(error))
      setBusy(false)
    }
  }

  let content
  if (!code) {
    content = (
      <>
        <p role="alert">{CODE_ERROR}</p>
        <CodeForm />
      </>
    )
  } else if (session.status === 'signed-in') {
    content = <Found key={`${session.user.user_id}/${code}`} code={code} />
  } else if (session.status === 'loading') {
    content = <p role="status">Loading.</p>
  } else {
    content = (
      <>
        <p>
          You are invited to a private tournament, code <strong>{code}</strong>. Solve as many
          puzzles as you can before the time is up.
        </p>
        <div className="actions">
          <button type="button" className="button-primary" disabled={busy} onClick={() => void asGuest()}>
            Continue as a guest
          </button>
          <p className="hint">No account needed. You see the tournament before you join it.</p>
          <Link to={withNext('/sign-in', here)} className="text-link">
            Sign in
          </Link>
          <Link to={withNext('/sign-up', here)} className="text-link">
            Create an account
          </Link>
        </div>
        <p className="form-error" role="alert">
          {failure}
        </p>
      </>
    )
  }

  return (
    <div className="cups">
      <Page title="Invitation">
        {content}
        <Link to="/tournaments" className="text-link">
          All tournaments
        </Link>
      </Page>
    </div>
  )
}
