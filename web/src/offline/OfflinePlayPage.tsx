import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { GameView, type OfflineGame } from '../game/GameView'
import { discard, hold, release } from '../game/registry'
import { storedShowMistakes } from '../game/settings'
import { createSoloSync, type SoloSync } from '../game/sync'
import type { GameFacts } from '../game/useSoloGame'
import { Page } from '../layout/Page'
import { beginAttempt, localTransport, MISTAKE_LIMIT, restartAttempt, viewOf } from './game'
import { usePlayer } from './player'
import type { Owner, SavedLevel } from './store'
import { useDevice } from './useDevice'
import '../game/play.css'

function Missing({ children }: { children: string }) {
  return (
    <Page title="Offline play">
      <p role="status">{children}</p>
      <p>
        <Link to="/offline" className="text-link">
          Go to offline play
        </Link>
      </p>
    </Page>
  )
}

interface Loaded {
  sync: SoloSync
  facts: GameFacts
  attemptId: string
}

/** The stored attempt as the page's game, begun if the level has none. */
function useAttempt(owner: Owner, levelId: string) {
  const [state, setState] = useState<Loaded | 'loading' | 'missing'>('loading')
  /** Goes up on restart: the new attempt is loaded in place of the old one. */
  const [round, setRound] = useState(0)
  const userId = owner.user_id

  useEffect(() => {
    let current = true
    let held: SoloSync | null = null
    beginAttempt(userId, levelId, storedShowMistakes()).then(
      (level) => {
        if (!current) return
        if (!level?.attempt) return setState('missing')
        const { id, showMistakes } = level.attempt
        const view = viewOf(level)
        held = createSoloSync(view, localTransport(owner, levelId, id))
        hold(userId, held)
        const facts = {
          gameId: view.game_id,
          levelId,
          difficulty: level.difficulty,
          showMistakes,
          mistakeLimit: showMistakes ? MISTAKE_LIMIT : null,
        }
        setState({ sync: held, facts, attemptId: id })
      },
      () => current && setState('missing'),
    )
    return () => {
      current = false
      if (held) release(userId, held)
    }
    // The owner is the same while the user id is: this component is keyed by it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId, levelId, round])

  async function restart() {
    if (typeof state !== 'string') discard(userId, state.facts.gameId)
    await restartAttempt(userId, levelId, storedShowMistakes())
    setRound((n) => n + 1)
  }

  return { state, restart }
}

function Game({ owner, levelId }: { owner: Owner; levelId: string }) {
  const navigate = useNavigate()
  const { state, restart } = useAttempt(owner, levelId)
  const device = useDevice(owner.user_id)

  if (state === 'missing') return <Missing>This level is not on this device.</Missing>
  const level = device?.levels.find((other) => other.levelId === levelId)
  if (state === 'loading' || !level) {
    return (
      <Page title="Offline play">
        <p role="status">Opening your game.</p>
      </Page>
    )
  }

  // The next one of the same difficulty that is still to be solved.
  const next = device!.levels.find(
    (other: SavedLevel) =>
      other.difficulty === level.difficulty && other.number > level.number && !other.solved,
  )
  const offline: OfflineGame = {
    number: level.number,
    restart,
    next: next ? () => navigate(`/offline/play/${next.levelId}`) : null,
    xp: level.solved?.resultId === state.attemptId ? level.solved.xp : null,
    refused: device!.results.some(
      (result) => result.resultId === state.attemptId && result.refused !== null,
    ),
  }
  return (
    <GameView
      key={state.attemptId}
      userId={owner.user_id}
      sync={state.sync}
      facts={state.facts}
      offline={offline}
    />
  )
}

export function OfflinePlayPage() {
  const { levelId = '' } = useParams()
  const player = usePlayer()
  if (!player) return <Missing>Downloaded levels are shown to the player who got them.</Missing>
  return <Game key={`${player.user_id}/${levelId}`} owner={player} levelId={levelId} />
}
