import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api/client'
import { friendlyMessage } from '../api/messages'
import type { Difficulty, RoomMode } from '../contract/rest'
import { DIFFICULTIES, DIFFICULTY_NAMES } from '../game/format'
import { Page } from '../layout/Page'
import { useSession } from '../session/context'
import { codeProblem, tidyCode } from './code'
import { ContinueLive } from './ContinueLive'
import { MODE_NAMES } from './names'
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
  const [mode, setMode] = useState<RoomMode>('race')
  const [difficulty, setDifficulty] = useState<Difficulty>('easy')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [text, setText] = useState('')
  const [problem, setProblem] = useState<string | null>(null)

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
          <button type="submit" className="button-primary" aria-disabled={busy}>
            Create room
          </button>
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
      </Page>
    </div>
  )
}
