import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client'
import { friendlyMessage } from '../api/messages'
import type { Difficulty } from '../contract/rest'
import { DIFFICULTIES, DIFFICULTY_NAMES } from '../game/format'
import { ShowMistakesToggle } from '../game/ShowMistakesToggle'
import { Page } from '../layout/Page'
import { useOffline } from '../net/connection'
import { useSession } from '../session/context'
import { sendResults, waitingUntil } from './outbox'
import { usePlayer } from './player'
import {
  addLevels,
  canStore,
  discardResult,
  removeLevels,
  type SavedLevel,
  type WaitingResult,
} from './store'
import { useDevice, type Device } from './useDevice'
import './offline.css'

const COUNTS = [5, 10, 20]
/** As many as the contract lets a download name as held already. */
export const MAX_HELD = 200

/** Said before anything is played: it cannot be changed afterwards. */
export const TERMS =
  'Offline games earn the base XP only: no bonus for speed or for no mistakes, and no best ' +
  'time. The day streak counts the day the server gets them. A downloaded level also earns ' +
  'no speed bonus online.'

function Download({ held }: { held: SavedLevel[] }) {
  const { ensurePlayer } = useSession()
  const offline = useOffline()
  const [difficulty, setDifficulty] = useState<Difficulty>('easy')
  const [count, setCount] = useState(10)
  const [busy, setBusy] = useState(false)
  const [said, setSaid] = useState('')
  const [error, setError] = useState<unknown>(null)

  async function download(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setSaid('')
    try {
      const player = await ensurePlayer()
      // Asks the browser not to clear the levels away when space runs short.
      void navigator.storage?.persist?.().catch(() => false)
      // Solved ones too: the server may not have their results yet.
      const exclude = held
        .filter((level) => level.difficulty === difficulty)
        .map((level) => level.levelId)
        .slice(-MAX_HELD)
      const answer = await api('downloadLevels', { body: { difficulty, count, exclude } })
      await addLevels(player.user_id, answer.levels)
      const got = answer.levels.length
      setSaid(
        got === 0
          ? 'There are no further levels of this difficulty to download.'
          : `${got} ${got === 1 ? 'level is' : 'levels are'} ready to play.`,
      )
    } catch (failure) {
      setError(failure)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel" aria-labelledby="download-title">
      <h2 id="download-title">Download levels</h2>
      <form className="download" onSubmit={(event) => void download(event)}>
        <label>
          Difficulty
          <select value={difficulty} onChange={(e) => setDifficulty(e.target.value as Difficulty)}>
            {DIFFICULTIES.map((name) => (
              <option key={name} value={name}>
                {DIFFICULTY_NAMES[name]}
              </option>
            ))}
          </select>
        </label>
        <label>
          How many
          <select value={count} onChange={(e) => setCount(Number(e.target.value))}>
            {COUNTS.map((n) => (
              <option key={n} value={n}>
                Next {n}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="primary" disabled={busy || offline}>
          {busy ? 'Downloading…' : 'Download'}
        </button>
      </form>
      {offline && <p className="hint">Downloading needs a connection.</p>}
      <p role="status">{said}</p>
      {error !== null && <p role="alert">{friendlyMessage(error)}</p>}
    </section>
  )
}

function state(level: SavedLevel, result: WaitingResult | undefined): string {
  if (level.attempt?.status === 'active' && level.attempt.seq > 0) return 'Unfinished'
  if (result?.refused) return 'Not accepted by the server'
  if (level.solved) {
    return level.solved.xp ? `Solved, +${level.solved.xp.amount} XP` : 'Solved, waiting to be sent'
  }
  return 'Ready'
}

function Levels({ userId, device }: { userId: string; device: Device }) {
  const { levels, results } = device
  const [confirming, setConfirming] = useState(false)

  if (levels.length === 0) return <p>No levels are downloaded yet.</p>
  return (
    <>
      {DIFFICULTIES.map((difficulty) => {
        const mine = levels.filter((level) => level.difficulty === difficulty)
        if (mine.length === 0) return null
        return (
          <section key={difficulty} aria-label={DIFFICULTY_NAMES[difficulty]}>
            <h2>{DIFFICULTY_NAMES[difficulty]}</h2>
            <ul className="downloads">
              {mine.map((level) => {
                const name = `${DIFFICULTY_NAMES[difficulty]} level ${level.number}`
                const result = results.find((r) => r.resultId === level.solved?.resultId)
                return (
                  <li key={level.levelId}>
                    <Link to={`/offline/play/${level.levelId}`} className="download-play">
                      <strong>Level {level.number}</strong>
                      <span>{state(level, result)}</span>
                    </Link>
                    <button
                      type="button"
                      aria-label={`Remove ${name}`}
                      onClick={() => void removeLevels(userId, [level.levelId])}
                    >
                      Remove
                    </button>
                  </li>
                )
              })}
            </ul>
          </section>
        )
      })}
      {confirming ? (
        <div className="confirm" role="group" aria-label="Remove all levels?">
          <p>Remove all downloaded levels? Unfinished games are lost. Solved ones are still sent.</p>
          <button
            type="button"
            onClick={() => {
              setConfirming(false)
              void removeLevels(
                userId,
                levels.map((level) => level.levelId),
              )
            }}
          >
            Yes, remove all
          </button>
          <button type="button" onClick={() => setConfirming(false)}>
            Keep them
          </button>
        </div>
      ) : (
        <button type="button" onClick={() => setConfirming(true)}>
          Remove all
        </button>
      )}
    </>
  )
}

/** What has not reached the server, so that nothing disappears without a word. */
function Waiting({ userId, results }: { userId: string | null; results: WaitingResult[] }) {
  const offline = useOffline()
  if (results.length === 0) return null
  const mine = results.filter((r) => r.userId === userId && !r.refused)
  const later = userId ? waitingUntil(userId) : null
  const rest = results.filter((r) => !mine.includes(r))
  const name = (r: WaitingResult) => `${DIFFICULTY_NAMES[r.difficulty]} level ${r.number}`

  return (
    <section className="panel" aria-labelledby="waiting-title">
      <h2 id="waiting-title">Waiting to be sent</h2>
      {mine.length > 0 && (
        <>
          <p>
            {mine.length} solved {mine.length === 1 ? 'game is' : 'games are'} kept on this device.
          </p>
          <p className="hint">
            {later
              ? 'The server takes no more for now. They are sent later, at the latest tomorrow.'
              : 'They are sent by themselves when there is a connection.'}
          </p>
          <button
            type="button"
            disabled={offline || later !== null}
            onClick={() => void sendResults(userId!)}
          >
            Send now
          </button>
        </>
      )}
      {rest.length > 0 && (
        <ul className="downloads">
          {rest.map((result) => (
            <li key={result.resultId}>
              <p>
                <strong>{name(result)}</strong>{' '}
                {result.refused
                  ? 'The server did not accept it.'
                  : `Solved by ${result.owner.display_name}. ${
                      result.owner.is_guest
                        ? 'That guest is no longer signed in here.'
                        : 'Sent when they sign in here again.'
                    }`}
              </p>
              <button
                type="button"
                aria-label={`Discard ${name(result)}`}
                onClick={() => void discardResult(result.resultId)}
              >
                Discard
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export function OfflinePage() {
  const player = usePlayer()
  const userId = player?.user_id ?? null
  const device = useDevice(userId)

  return (
    <div className="offline">
      <Page title="Offline play">
        {!canStore() ? (
          <p role="alert">This browser cannot keep levels on the device.</p>
        ) : (
          <>
            <p>Download levels now and solve them without a connection, without hints.</p>
            <p className="notice">{TERMS}</p>
            <Waiting userId={userId} results={device?.results ?? []} />
            {/* Kept while the list changes: it has something to say after a download. */}
            <Download held={device?.levels ?? []} />
            <ShowMistakesToggle hints={false} />
            {!device ? (
              <p role="status">Looking on this device.</p>
            ) : (
              userId && <Levels userId={userId} device={device} />
            )}
          </>
        )}
      </Page>
    </div>
  )
}
