import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import type { Me, Tournament } from '../contract/rest'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { cancelTournament, getStandings, getTournament, joinTournament, startTournament } from './calls'
import { inviteLink } from './code'
import { standingsEvery, tournamentEvery } from './every'
import { countdown, difficultyName, localTime, minutesOf, players } from './format'
import { tournamentMessage, type Doing } from './messages'
import { PlayerGate } from './PlayerGate'
import { Standings } from './Standings'
import { usePoll, type Polled } from './usePoll'
import { useServerNow } from './useServerNow'
import './tournaments.css'

function Rules() {
  return (
    <section className="panel" aria-labelledby="rules-title">
      <h2 id="rules-title">How it works</h2>
      <ul className="rules">
        <li>Solve as many puzzles as you can. Everyone gets the same ones, in the same order.</li>
        <li>A wrong digit freezes you for 10 seconds.</li>
        <li>You may skip one puzzle every 10 minutes. It counts for nothing.</li>
        <li>Most solved wins. A tie goes to whoever finished their last one first.</li>
        <li>The clock does not stop when you leave.</li>
      </ul>
    </section>
  )
}

/** A button that asks before it does something. */
function Confirmed({
  label,
  question,
  yes,
  no,
  busy,
  onYes,
}: {
  label: string
  question: string
  yes: string
  no: string
  busy: boolean
  onYes: () => Promise<void>
}) {
  const [asking, setAsking] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  const wasAsking = useRef(false)
  useEffect(() => {
    if (wasAsking.current && !asking) button.current?.focus()
    wasAsking.current = asking
  }, [asking])
  if (!asking) {
    return (
      <button type="button" ref={button} onClick={() => setAsking(true)}>
        {label}
      </button>
    )
  }
  return (
    <div className="confirm" role="group" aria-label={question}>
      <p>{question}</p>
      <button type="button" disabled={busy} onClick={() => void onYes().then(() => setAsking(false))}>
        {yes}
      </button>
      <button type="button" ref={(node) => node?.focus()} onClick={() => setAsking(false)}>
        {no}
      </button>
    </div>
  )
}

function Copy({ label, value }: { label: string; value: string }) {
  const [said, setSaid] = useState('')
  async function copy() {
    try {
      await navigator.clipboard.writeText(value)
      setSaid('Copied.')
    } catch {
      setSaid('Select the text and copy it yourself.')
    }
  }
  return (
    <div className="field">
      <label>
        {label}
        <input readOnly value={value} onFocus={(e) => e.target.select()} />
      </label>
      <button type="button" aria-label={`Copy ${label.toLowerCase()}`} onClick={() => void copy()}>
        Copy
      </button>
      <span role="status" className="copy-said">
        {said}
      </span>
    </div>
  )
}

function Share({ code }: { code: string }) {
  return (
    <section className="panel" aria-labelledby="share-title">
      <h2 id="share-title">Invite friends</h2>
      <Copy label="Code" value={code} />
      <Copy label="Invite link" value={inviteLink(code)} />
    </section>
  )
}

function Details({
  t,
  user,
  polled,
}: {
  t: Tournament
  user: Me
  polled: Polled<Tournament>
}) {
  const navigate = useNavigate()
  const now = useServerNow(500)
  const [busy, setBusy] = useState<Doing | null>(null)
  const [failure, setFailure] = useState('')
  const starts = Date.parse(t.starts_at)
  const ends = Date.parse(t.ends_at)
  const id = t.tournament_id
  const play = `/tournaments/${id}/play`
  const over = t.status === 'ended' || t.status === 'cancelled'
  const canJoin = !t.joined && !over && now < Date.parse(t.join_closes_at)

  // Waiting here, the player is taken along when it starts.
  const before = useRef(t.status)
  useEffect(() => {
    if (before.current === 'upcoming' && t.status === 'running' && t.joined) {
      navigate(play)
    }
    before.current = t.status
  }, [t.status, t.joined, navigate, play])

  async function act(doing: Doing, call: () => Promise<Tournament>) {
    setBusy(doing)
    setFailure('')
    try {
      polled.set(await call())
    } catch (error) {
      setFailure(tournamentMessage(error, doing))
    }
    // What the page shows may be why it failed, and the timers need the new times.
    polled.refresh()
    setBusy(null)
  }

  const standings = t.status === 'running' || t.status === 'ended'

  return (
    <Page title={t.name}>
      <p className="facts">
        {t.kind === 'public' ? 'Public' : 'Private'} · {difficultyName(t.difficulty)} ·{' '}
        {minutesOf(t)} minutes · <time dateTime={t.starts_at}>{localTime(t.starts_at)}</time> ·{' '}
        {players(t.participant_count)}
      </p>

      {polled.error !== null && (
        <p role="alert" className="notice">
          {tournamentMessage(polled.error)} Showing what was last known.
        </p>
      )}

      {t.status === 'cancelled' && <p className="notice">This tournament was cancelled.</p>}
      {t.status === 'upcoming' && (
        <p className="big-time">
          {now < starts ? (
            <>
              Starts in <span role="timer">{countdown(starts - now)}</span>
            </>
          ) : (
            'Starting now.'
          )}
        </p>
      )}
      {t.status === 'running' && (
        <p className="big-time">
          {now < ends ? (
            <>
              Ends in <span role="timer">{countdown(ends - now)}</span>
            </>
          ) : (
            'Time is up.'
          )}
        </p>
      )}
      {t.status === 'ended' && (
        <p className="big-time">{t.results_final ? 'Final results' : 'Results are coming in'}</p>
      )}

      <div className="actions">
        {t.joined && t.status === 'upcoming' && (
          <p>
            <strong>You are in.</strong> Keep this page open: you are taken to the first puzzle
            when it starts.
          </p>
        )}
        {t.joined && t.status === 'running' && now < ends && (
          <Link to={play} className="button-link">
            Play now
          </Link>
        )}
        {canJoin &&
          (t.kind === 'public' && user.is_guest ? (
            <>
              <p>The daily tournament needs an account.</p>
              <Link to={withNext('/sign-up', `/tournaments/${id}`)} className="button-link">
                Create an account to join
              </Link>
              <Link to={withNext('/sign-in', `/tournaments/${id}`)} className="text-link">
                Sign in
              </Link>
            </>
          ) : (
            <button
              type="button"
              className="button-primary"
              disabled={busy !== null}
              onClick={() => void act('join', () => joinTournament(id, t.join_code))}
            >
              {t.status === 'running' ? 'Join late' : 'Join'}
            </button>
          ))}
        {canJoin && t.status === 'running' && (
          <p>It is already running. You get no extra time.</p>
        )}
        {!t.joined && !over && !canJoin && <p>Joining has closed.</p>}
      </div>

      {t.is_host && t.status === 'upcoming' && (
        <div className="actions">
          {starts - now > 10_000 && (
            <Confirmed
              label="Start now"
              question={`Start in 10 seconds for all ${players(t.participant_count)}?`}
              yes="Yes, start"
              no="Not yet"
              busy={busy !== null}
              onYes={() => act('start', () => startTournament(id))}
            />
          )}
          <Confirmed
            label="Cancel tournament"
            question="Cancel it for everyone? This cannot be undone."
            yes="Yes, cancel"
            no="Keep it"
            busy={busy !== null}
            onYes={() => act('cancel', () => cancelTournament(id))}
          />
        </div>
      )}
      <p className="form-error" role="alert">
        {failure}
      </p>

      {t.join_code && !over && <Share code={t.join_code} />}
      {t.status === 'upcoming' && t.kind === 'private' && (
        <section className="panel" aria-labelledby="who-title">
          <h2 id="who-title">Who takes part</h2>
          <p>
            {players(t.participant_count)} so far. Names appear in the standings once it starts.
          </p>
        </section>
      )}
      {standings && <Table tournament={t} />}
      {t.status === 'ended' && t.joined && (
        <p className="hint">
          XP for the puzzles you solved is added to your account when the results are final.
        </p>
      )}
      <Rules />
      <Link to="/tournaments" className="text-link">
        All tournaments
      </Link>
    </Page>
  )
}

function Table({ tournament }: { tournament: Tournament }) {
  const polled = usePoll(
    (signal) => getStandings(tournament.tournament_id, signal),
    standingsEvery,
  )
  const { refresh } = polled
  // The start, the end and joining change the table at once.
  const seen = useRef(`${tournament.status}/${tournament.joined}`)
  useEffect(() => {
    const now = `${tournament.status}/${tournament.joined}`
    if (seen.current !== now) {
      seen.current = now
      refresh()
    }
  }, [tournament.status, tournament.joined, refresh])
  return (
    <section className="panel" aria-labelledby="standings-title">
      <h2 id="standings-title">Standings</h2>
      {polled.error !== null && <p role="alert">{tournamentMessage(polled.error)}</p>}
      {polled.data ? (
        <Standings standings={polled.data} />
      ) : (
        polled.error === null && <p role="status">Loading standings.</p>
      )}
    </section>
  )
}

function Loaded({ id, user }: { id: string; user: Me }) {
  const polled = usePoll((signal) => getTournament(id, signal), tournamentEvery)
  if (polled.data) return <Details t={polled.data} user={user} polled={polled} />
  return (
    <Page title="Tournament">
      {polled.error === null ? (
        <p role="status">Loading the tournament.</p>
      ) : (
        <>
          <p role="alert">{tournamentMessage(polled.error)}</p>
          <button type="button" onClick={polled.refresh}>
            Try again
          </button>
          <Link to="/tournaments" className="text-link">
            All tournaments
          </Link>
        </>
      )}
    </Page>
  )
}

export function TournamentPage() {
  const { tournamentId = '' } = useParams()
  const here = `/tournaments/${tournamentId}`
  return (
    <div className="cups">
      <PlayerGate
        title="Tournament"
        signedOut={(ended) => (
          <Page title="Tournament">
            {ended && <p className="notice">You were signed out. Please sign in again.</p>}
            <p>Sign in to see this tournament. The daily tournament needs an account.</p>
            <div className="actions">
              <Link to={withNext('/sign-up', here)} className="button-link">
                Create an account
              </Link>
              <Link to={withNext('/sign-in', here)} className="text-link">
                Sign in
              </Link>
              <Link to="/tournaments" className="text-link">
                I have a code
              </Link>
            </div>
          </Page>
        )}
      >
        {(user) => <Loaded key={`${user.user_id}/${tournamentId}`} id={tournamentId} user={user} />}
      </PlayerGate>
    </div>
  )
}
