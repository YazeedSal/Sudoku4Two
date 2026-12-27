import { useEffect, useState, type FormEvent } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router'
import { api } from '../api/client'
import { friendlyMessage } from '../api/messages'
import type { Difficulty, RoomMode } from '../contract/rest'
import { DIFFICULTIES, DIFFICULTY_NAMES } from '../game/format'
import { Page } from '../layout/Page'
import { useSession } from '../session/context'
import { codeProblem, tidyCode } from './code'
import { ContinueLive } from './ContinueLive'
import { MODE_NAMES } from './names'
import { QuickSearch, type Wanted } from './QuickSearch'
import { setReactionsOn, useReactionsOn } from './reactions'
import { rememberSeat } from './seats'
import '../forms/forms.css'
import './live.css'

const MODES: Record<RoomMode, string> = {
  race: 'Same puzzle, two boards. First to solve it wins.',
  coop: 'One board, solved together.',
}

export function TogetherPage() {
  const { ensurePlayer } = useSession()
  const navigate = useNavigate()
  const [search] = useSearchParams()
  const [mode, setMode] = useState<RoomMode>(search.get('mode') === 'coop' ? 'coop' : 'race')
  const [difficulty, setDifficulty] = useState<Difficulty>('easy')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [text, setText] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  const location = useLocation()
  // A match that did not start sends its player here to search again.
  const [searching, setSearching] = useState<Wanted | null>(
    () => (location.state as { quick?: Wanted } | null)?.quick ?? null,
  )
  const reactions = useReactionsOn()

  // A reload must not start a search by itself.
  useEffect(() => {
    if (location.state) navigate(location.pathname, { replace: true, state: null })
  }, [location, navigate])

  async function create(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      const player = await ensurePlayer()
      const room = await api('createRoom', { body: { mode, difficulty } })
      rememberSeat(player.user_id, room.game_id, { mode })
      navigate(`/live/${room.game_id}`)
    } catch (failure) {
      setError(failure)
      setBusy(false)
    }
  }

  function enter(event: FormEvent) {
    event.preventDefault()
    const code = tidyCode(text)
    const found = codeProblem(code)
    setProblem(found)
    if (!found) navigate(`/join/${code}`)
  }

  if (searching) {
    return (
      <QuickSearch wanted={searching} onChange={setSearching} onCancel={() => setSearching(null)} />
    )
  }

  return (
    <div className="together">
      <Page title="Play together">
        <ContinueLive />
        <form className="form" onSubmit={(event) => void create(event)}>
          <fieldset className="choices">
            <legend>How to play</legend>
            {(['race', 'coop'] as const).map((value) => (
              <label key={value} className="choice">
                <input
                  type="radio"
                  name="mode"
                  checked={mode === value}
                  onChange={() => setMode(value)}
                />
                <strong>{MODE_NAMES[value]}</strong>
                <span>{MODES[value]}</span>
              </label>
            ))}
          </fieldset>
          <fieldset className="choices choices-row">
            <legend>Difficulty</legend>
            {DIFFICULTIES.map((value) => (
              <label key={value} className="choice">
                <input
                  type="radio"
                  name="difficulty"
                  checked={difficulty === value}
                  onChange={() => setDifficulty(value)}
                />
                <strong>{DIFFICULTY_NAMES[value]}</strong>
              </label>
            ))}
          </fieldset>
          {error !== null && <p role="alert">{friendlyMessage(error)}</p>}
          <div className="start-actions">
            <button
              type="button"
              className="button-primary"
              onClick={() => setSearching({ mode, difficulty })}
            >
              Quick match
            </button>
            <button type="submit" aria-disabled={busy}>
              Create room
            </button>
          </div>
          <p className="hint">Quick match finds anybody. A room is for a friend.</p>
        </form>

        <form className="panel form" onSubmit={enter} noValidate>
          <h2>Have a code?</h2>
          <div className="field">
            <label htmlFor="code">Room code</label>
            <div className="field-line">
              <input
                id="code"
                className="code-input"
                value={text}
                autoComplete="off"
                autoCapitalize="characters"
                spellCheck={false}
                aria-invalid={problem !== null}
                aria-describedby="code-problem"
                onChange={(event) => {
                  setText(event.target.value)
                  setProblem(null)
                }}
              />
              <button type="submit">Join</button>
            </div>
            <p id="code-problem" className="field-error" role="alert">
              {problem}
            </p>
          </div>
        </form>

        <label className="setting">
          <input
            type="checkbox"
            checked={reactions}
            onChange={(event) => setReactionsOn(event.target.checked)}
          />
          Show reactions in games
        </label>
      </Page>
    </div>
  )
}
