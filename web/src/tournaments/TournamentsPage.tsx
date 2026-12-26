import { Link } from 'react-router'
import type { Tournament, TournamentList } from '../contract/rest'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { listTournaments } from './calls'
import { CodeForm } from './CodeForm'
import { tournamentMessage } from './messages'
import { PlayerGate } from './PlayerGate'
import { TournamentCard } from './TournamentCard'
import { usePoll } from './usePoll'
import { useServerNow } from './useServerNow'
import './tournaments.css'

const LIST_EVERY_MS = 30_000

const ABOUT =
  'Solve as many puzzles as you can before the time is up. Every day there is one public tournament of 60 minutes, and you can host private ones for friends.'

function CodeSection() {
  return (
    <section className="panel" aria-labelledby="code-title">
      <h2 id="code-title">Have a code?</h2>
      <CodeForm />
    </section>
  )
}

function SignedOut({ ended }: { ended: boolean }) {
  return (
    <Page title="Tournaments">
      {ended && <p className="notice">You were signed out. Please sign in again.</p>}
      <p>{ABOUT}</p>
      <p>The daily tournament needs an account.</p>
      <div className="actions">
        <Link to={withNext('/sign-up', '/tournaments')} className="button-link">
          Create an account
        </Link>
        <Link to={withNext('/sign-in', '/tournaments')} className="text-link">
          Sign in
        </Link>
      </div>
      <CodeSection />
    </Page>
  )
}

function sections(items: Tournament[], now: number) {
  const open = items.filter((t) => t.status !== 'cancelled' && Date.parse(t.ends_at) > now)
  // Sorted by start: the first public one is today's, running or next.
  const daily = open.find((t) => t.kind === 'public') ?? null
  const rest = open.filter((t) => t !== daily)
  return {
    daily,
    running: rest.filter((t) => Date.parse(t.starts_at) <= now),
    upcoming: rest.filter((t) => Date.parse(t.starts_at) > now),
    over: items.filter((t) => !open.includes(t)).reverse(),
  }
}

function Section({ title, items, now }: { title: string; items: Tournament[]; now: number }) {
  if (items.length === 0) return null
  return (
    <section className="panel" aria-label={title}>
      <h2>{title}</h2>
      <ul className="cards">
        {items.map((t) => (
          <li key={t.tournament_id}>
            <TournamentCard tournament={t} now={now} />
          </li>
        ))}
      </ul>
    </section>
  )
}

function List({ guest }: { guest: boolean }) {
  const list = usePoll<TournamentList>(listTournaments, () => LIST_EVERY_MS)
  const now = useServerNow(1000)
  const found = list.data ? sections(list.data.items, now) : null

  return (
    <Page title="Tournaments">
      <p>{ABOUT}</p>
      {list.error !== null && (
        <div role="alert" className="notice">
          <p>{tournamentMessage(list.error)}</p>
          <button type="button" onClick={list.refresh}>
            Try again
          </button>
        </div>
      )}
      {!list.data && list.error === null && <p role="status">Loading tournaments.</p>}
      {found && (
        <>
          {found.daily ? (
            <TournamentCard tournament={found.daily} now={now} featured />
          ) : (
            <p className="notice">The next daily tournament has not been announced yet.</p>
          )}
          <Section title="Running" items={found.running} now={now} />
          <Section title="Coming up" items={found.upcoming} now={now} />
        </>
      )}
      <section className="panel" aria-labelledby="host-title">
        <h2 id="host-title">Play with friends</h2>
        {guest ? (
          <p>
            Hosting needs an account.{' '}
            <Link to={withNext('/sign-up', '/tournaments/new')} className="text-link">
              Create one
            </Link>
          </p>
        ) : (
          <Link to="/tournaments/new" className="button-link">
            Host a private tournament
          </Link>
        )}
      </section>
      <CodeSection />
      {found && <Section title="Recently ended" items={found.over} now={now} />}
    </Page>
  )
}

export function TournamentsPage() {
  return (
    <div className="cups">
      <PlayerGate title="Tournaments" signedOut={(ended) => <SignedOut ended={ended} />}>
        {(user) => <List key={user.user_id} guest={user.is_guest} />}
      </PlayerGate>
    </div>
  )
}
