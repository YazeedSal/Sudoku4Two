import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router'
import { friendlyMessage } from '../api/messages'
import { focusOnShow } from '../pages/focusOnShow'
import { DIFFICULTY_NAMES, formatTime } from './format'
import type { OfflineGame } from './GameView'
import { findLevel, type LevelInfo } from './levelInfo'
import { startLevel } from './startLevel'
import type { GameFacts } from './useSoloGame'
import type { Snapshot } from './sync'
import { XpReward } from './XpReward'

interface Props {
  facts: GameFacts
  game: Snapshot
  info: LevelInfo | null
  /** Whether the game was over already when the page opened. */
  wasOver: boolean
  onRestart: () => void
  restarting: boolean
  offline?: OfflineGame
}

function Panel({ title, tone, children }: { title: string; tone?: 'bad'; children: ReactNode }) {
  return (
    <section className={tone ? 'result result-bad' : 'result'} aria-labelledby="result-title">
      <h2 id="result-title" tabIndex={-1} ref={focusOnShow}>
        {title}
      </h2>
      {children}
    </section>
  )
}

export function ResultPanel({
  facts,
  game,
  info,
  wasOver,
  onRestart,
  restarting,
  offline,
}: Props) {
  const navigate = useNavigate()
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const mounted = useRef(true)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])
  const levels = `/levels/${facts.difficulty}`
  const back = offline ? (
    <Link to="/offline" className="text-link">
      Back to offline play
    </Link>
  ) : (
    <Link to={levels} state={{ play: true }} className="text-link">
      Back to {DIFFICULTY_NAMES[facts.difficulty].toLowerCase()} levels
    </Link>
  )

  async function next() {
    setBusy(true)
    setError(null)
    try {
      // Asked again: the next level may have been started since this page opened.
      const found = await findLevel(facts.difficulty, facts.levelId)
      if (!found?.next) {
        if (mounted.current) navigate(levels, { state: { play: true } })
        return
      }
      const id = found.next.active_game_id ?? (await startLevel(found.next.level_id)).game_id
      if (mounted.current) navigate(`/play/${id}`)
    } catch (failure) {
      if (mounted.current) {
        setError(failure)
        setBusy(false)
      }
    }
  }

  if (game.status === 'abandoned') {
    return (
      <Panel title="This attempt is closed">
        <p>The level was started again somewhere else, so play carries on there.</p>
        <div className="result-actions">
          <Link to={levels} state={{ play: true }} className="button-link">
            Find it in the levels
          </Link>
        </div>
      </Panel>
    )
  }

  if (game.status === 'failed') {
    return (
      <Panel title="Three mistakes" tone="bad">
        <p>That was mistake {facts.mistakeLimit}. This attempt is over.</p>
        <div className="result-actions">
          <button type="button" className="primary" disabled={restarting} onClick={onRestart}>
            Restart level
          </button>
          {back}
        </div>
      </Panel>
    )
  }

  const duration = game.result?.duration_ms ?? game.timer.elapsedMs
  const best = info?.level.best_time_ms
  // The best time was asked for before this game ended, or else already includes it.
  const hinted = game.hintsUsed > 0
  const isBest = !hinted && best !== undefined && (best === null || duration <= best)

  return (
    <Panel title="Solved!">
      <dl className="stats">
        <div>
          <dt>Time</dt>
          <dd>{formatTime(duration)}</dd>
        </div>
        {game.mistakes !== null && (
          <div>
            <dt>Mistakes</dt>
            <dd>{game.mistakes}</dd>
          </div>
        )}
        {hinted && (
          <div>
            <dt>Hints</dt>
            <dd>{game.hintsUsed}</dd>
          </div>
        )}
        {best != null && !isBest && (
          <div>
            <dt>Best</dt>
            <dd>{formatTime(best)}</dd>
          </div>
        )}
      </dl>
      {isBest && <p className="new-best">{wasOver ? 'Your best time.' : 'New best time!'}</p>}
      <XpReward xp={offline ? offline.xp : game.xp} />
      {offline && !offline.xp && (
        <p className="hint" role="status">
          {offline.refused
            ? 'The server did not accept this result. See offline play.'
            : 'Saved on this device. Your XP is added when it reaches the server.'}
        </p>
      )}
      {hinted && <p className="hint">No bonuses or best time with hints.</p>}
      {error !== null && <p role="alert">{friendlyMessage(error)}</p>}
      <div className="result-actions">
        {(offline ? offline.next !== null : info?.next !== null) && (
          <button
            type="button"
            className="primary"
            disabled={busy}
            onClick={offline ? offline.next! : () => void next()}
          >
            Next level
          </button>
        )}
        {offline && (
          <button type="button" disabled={restarting} onClick={onRestart}>
            Play again
          </button>
        )}
        {back}
      </div>
    </Panel>
  )
}
