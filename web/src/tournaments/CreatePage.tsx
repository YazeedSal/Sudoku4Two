import { useId } from 'react'
import { Link, useNavigate } from 'react-router'
import type { TournamentDifficulty } from '../contract/rest'
import { Field, Submit } from '../forms/Field'
import { rejectedFields, useForm } from '../forms/useForm'
import { DIFFICULTIES } from '../game/format'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { createTournament } from './calls'
import { difficultyName } from './format'
import { tournamentMessage } from './messages'
import { PlayerGate } from './PlayerGate'
import { serverNow } from './serverClock'
import './tournaments.css'

const WEEK_MS = 7 * 24 * 60 * 60_000
const NAME_ERROR = 'Give it a name of 1 to 40 characters.'
const LENGTH_ERROR = 'Choose 10 to 120 minutes.'
const START_ERROR = 'Choose a date and time within the next 7 days.'

function checkStart(value: string): string | undefined {
  const at = new Date(value).getTime()
  // Ten seconds for the request to get there: the server takes no start in the past.
  return at > serverNow() + 10_000 && at <= serverNow() + WEEK_MS ? undefined : START_ERROR
}

function Form() {
  const navigate = useNavigate()
  const difficultyId = useId()
  const form = useForm({
    initial: { name: '', difficulty: 'mix', length: '30', start: 'soon', at: '' },
    check: ({ name, length, start, at }) => ({
      name: name.trim() && [...name.trim()].length <= 40 ? undefined : NAME_ERROR,
      length: /^\d+$/.test(length) && +length >= 10 && +length <= 120 ? undefined : LENGTH_ERROR,
      at: start === 'at' ? checkStart(at) : undefined,
    }),
    async send({ name, difficulty, length, start, at }) {
      const created = await createTournament({
        name: name.trim(),
        difficulty: difficulty as TournamentDifficulty,
        length_minutes: Number(length),
        starts_at: start === 'at' ? new Date(at).toISOString() : null,
      })
      navigate(`/tournaments/${created.tournament_id}`, { replace: true })
    },
    failureMessage: (error) => tournamentMessage(error, 'create'),
    fieldError: (error) =>
      rejectedFields(error, {
        name: ['name', NAME_ERROR],
        length_minutes: ['length', LENGTH_ERROR],
        starts_at: ['at', START_ERROR],
      }),
  })
  const start = form.field('start')
  const difficulty = form.field('difficulty')

  return (
    <form className="form" {...form.props}>
      <Field label="Name" maxLength={40} autoComplete="off" {...form.field('name')} />
      <div className="field">
        <label htmlFor={difficultyId}>Puzzles</label>
        <select
          id={difficultyId}
          value={difficulty.value}
          onChange={(e) => difficulty.onChange(e.target.value)}
        >
          {(['mix', ...DIFFICULTIES] as const).map((d) => (
            <option key={d} value={d}>
              {difficultyName(d)}
            </option>
          ))}
        </select>
      </div>
      <Field
        label="Length in minutes"
        type="number"
        inputMode="numeric"
        min={10}
        max={120}
        hint="10 to 120"
        {...form.field('length')}
      />
      <fieldset className="choices">
        <legend>Start</legend>
        {(
          [
            ['soon', 'In 15 minutes, or sooner when you press Start'],
            ['at', 'At a date and time'],
          ] as const
        ).map(([value, label]) => (
          <label key={value}>
            <input
              type="radio"
              name="start"
              value={value}
              checked={start.value === value}
              onChange={() => start.onChange(value)}
            />
            {label}
          </label>
        ))}
      </fieldset>
      {start.value === 'at' && (
        <Field
          label="Date and time"
          type="datetime-local"
          hint="Your own time zone, at most 7 days ahead"
          {...form.field('at')}
        />
      )}
      <Submit busy={form.busy} failure={form.failure} busyText="Creating…">
        Create
      </Submit>
    </form>
  )
}

export function CreatePage() {
  const here = '/tournaments/new'
  const account = (
    <Page title="Host a tournament">
      <p>Hosting a tournament needs an account.</p>
      <div className="actions">
        <Link to={withNext('/sign-up', here)} className="button-link">
          Create an account
        </Link>
        <Link to={withNext('/sign-in', here)} className="text-link">
          Sign in
        </Link>
      </div>
    </Page>
  )
  return (
    <div className="cups">
      <PlayerGate title="Host a tournament" signedOut={() => account}>
        {(user) =>
          user.is_guest ? (
            account
          ) : (
            <Page title="Host a tournament">
              <Form />
              <Link to="/tournaments" className="text-link">
                All tournaments
              </Link>
            </Page>
          )
        }
      </PlayerGate>
    </div>
  )
}
