import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { friendlyMessage } from '../api/messages'
import { Board } from '../board/Board'
import { remainingCounts } from '../board/cells'
import { Controls } from '../board/Controls'
import { useBoardKeys } from '../board/useBoardKeys'
import { useMoveInput } from '../board/useMoveInput'
import type { CellIndex, XpGain } from '../contract/rest'
import { usePageTitle } from '../layout/usePageTitle'
import { DIFFICULTY_NAMES } from './format'
import { GameClock } from './GameClock'
import { hintMarks, type HintView } from './hintMarks'
import { HintPanel } from './HintPanel'
import { forgetGame, rememberGame } from './lastGame'
import { findLevel, type LevelInfo } from './levelInfo'
import { MistakeCounter } from './MistakeCounter'
import { discard } from './registry'
import { ResultPanel } from './ResultPanel'
import { startLevel } from './startLevel'
import type { Snapshot, SoloSync } from './sync'
import { useSoloGame, type GameFacts } from './useSoloGame'

/** What is said about the board itself. Wrongness is only what the server has said. */
function boardMessage(game: Snapshot, limit: number | null): string {
  if (game.status !== 'active' || game.paused) return ''
  if (game.board.wrong_cells.length > 0 && game.mistakes !== null) {
    return `Wrong digit. Mistake ${game.mistakes} of ${limit}.`
  }
  // Only once the server has had every digit and still not called it solved.
  if (game.pending === 0 && !game.board.grid.includes('0') && game.mistakes === null) {
    return 'The grid is full, but something is not right.'
  }
  return ''
}

function connectionMessage(game: Snapshot): string {
  if (game.full) return 'Too many moves are waiting. Please wait for the connection.'
  if (game.connection === 'retrying') {
    return game.pending > 0
      ? 'Offline. Your moves are kept.'
      : 'Offline. Trying again.'
  }
  if (game.connection === 'slow') return 'Slow connection. Saving.'
  return ''
}

/** What a game played on the device brings instead of asking the server. */
export interface OfflineGame {
  number: number
  restart: () => Promise<unknown>
  /** Opens the next downloaded level; null if there is none. */
  next: (() => void) | null
  /** What the server gave for this game, null until it has it. */
  xp: XpGain | null
  /** The server will not take it. */
  refused: boolean
}

interface Props {
  userId: string
  sync: SoloSync
  facts: GameFacts
  offline?: OfflineGame
}

export function GameView({ userId, sync, facts, offline }: Props) {
  const navigate = useNavigate()
  const game = useSoloGame(sync)
  const [wasOver] = useState(() => sync.get().status !== 'active')
  const [selected, setSelected] = useState<CellIndex | null>(null)
  const [info, setInfo] = useState<LevelInfo | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [restarting, setRestarting] = useState(false)
  const [restartError, setRestartError] = useState<unknown>(null)
  /** The warning before a game's first hint is on screen. */
  const [asking, setAsking] = useState(false)
  /** How far into the hint the player has gone. Belongs to one hint. */
  const [shown, setShown] = useState<HintView & { of: unknown }>({
    of: null,
    full: false,
    step: 0,
  })
  const area = useRef<HTMLDivElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const resume = useRef<HTMLButtonElement>(null)
  const mounted = useRef(true)

  const over = game.status !== 'active'
  const playable = !over && !game.paused && !game.halted
  const input = useMoveInput({
    board: game.board,
    selected,
    send: sync.move,
    restore: sync.restore,
    isWrong: sync.isWrong,
    active: playable,
  })
  useBoardKeys({ area, selected, onSelect: setSelected, input })

  const hint = playable ? game.hint : null
  const view: HintView = shown.of === hint ? shown : { full: false, step: 0 }
  const warning = asking && playable && game.hintsUsed === 0
  const hinting = playable && (warning || !!hint || game.hintPending || game.hintError !== null)

  function askForHint() {
    if (game.hintsUsed === 0) setAsking(true)
    else sync.requestHint()
  }

  function closeHint() {
    setAsking(false)
    sync.dismissHint()
    // Back to where the player was, once the button can be had again.
    setTimeout(() => area.current?.querySelector<HTMLElement>('.key-hint')?.focus())
  }

  const number = offline?.number ?? info?.level.number ?? null
  const name = `${DIFFICULTY_NAMES[facts.difficulty]}${number === null ? '' : ` ${number}`}`
  const onDevice = offline !== undefined
  const leave = onDevice ? '/offline' : `/levels/${facts.difficulty}`
  usePageTitle(name)

  useEffect(() => {
    mounted.current = true
    // The heading that had the focus while loading is gone.
    if (document.activeElement === document.body) heading.current?.focus()
    return () => {
      mounted.current = false
    }
  }, [])

  // Its number and best time. Asked again at the end if it could not be had before.
  const missing = info === null && !onDevice
  useEffect(() => {
    if (!missing) return
    const abort = new AbortController()
    findLevel(facts.difficulty, facts.levelId, abort.signal).then(setInfo, () => {})
    return () => abort.abort()
  }, [facts, missing, over])

  useEffect(() => {
    // Kept on the device, and listed on the offline page.
    if (onDevice) return
    if (over || game.halted === 'not-found') forgetGame(facts.gameId)
    else {
      rememberGame({ userId, gameId: facts.gameId, difficulty: facts.difficulty, number })
    }
  }, [userId, facts, number, over, game.halted, onDevice])

  // The covered grid gives the focus to the button that uncovers it, and takes it back.
  const wasPaused = useRef(false)
  useEffect(() => {
    if (game.paused) resume.current?.focus()
    else if (wasPaused.current) {
      area.current?.querySelector<HTMLElement>('[role="gridcell"][tabindex="0"]')?.focus()
    }
    wasPaused.current = game.paused
  }, [game.paused])

  async function restart() {
    setRestarting(true)
    setRestartError(null)
    try {
      if (offline) {
        await offline.restart()
        return
      }
      const fresh = await startLevel(facts.levelId)
      // Moves still waiting belong to the attempt just given up.
      discard(userId, facts.gameId)
      if (mounted.current) navigate(`/play/${fresh.game_id}`, { replace: true })
    } catch (error) {
      if (!mounted.current) return
      setRestartError(error)
      setRestarting(false)
      setConfirming(false)
    }
  }

  const restartControl = confirming ? (
    <div className="confirm" role="group" aria-label="Restart this level?">
      <p>Restart? Your progress in this attempt is lost.</p>
      <button type="button" disabled={restarting} onClick={() => void restart()}>
        Yes, restart
      </button>
      <button type="button" onClick={() => setConfirming(false)} ref={(node) => node?.focus()}>
        Keep playing
      </button>
    </div>
  ) : (
    <button type="button" className="restart" onClick={() => setConfirming(true)}>
      Restart level
    </button>
  )

  return (
    <div
      className={['play-page', over && 'play-over', hinting && 'play-hinting']
        .filter(Boolean)
        .join(' ')}
      ref={area}
    >
      <div className="play-bar">
        <h1 tabIndex={-1} ref={heading}>
          {name}
        </h1>
        <GameClock timer={game.timer} />
        {!over && (
          <button
            type="button"
            className="pause-button"
            aria-label={game.paused ? 'Resume' : 'Pause'}
            onClick={() => sync.setPaused(!game.paused)}
          >
            <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
              <path d={game.paused ? 'M8 5l11 7-11 7z' : 'M8 5v14 M16 5v14'} />
            </svg>
          </button>
        )}
        <MistakeCounter mistakes={game.mistakes} limit={facts.mistakeLimit ?? 3} />
      </div>

      <div className="play-board">
        <div style={game.paused ? { visibility: 'hidden' } : undefined}>
          <Board
            board={game.board}
            selected={selected}
            onSelect={setSelected}
            marks={hint ? hintMarks(hint, view) : undefined}
          />
        </div>
        {game.paused && (
          <div className="cover">
            <p className="cover-title">Paused</p>
            <button type="button" className="primary" ref={resume} onClick={() => sync.setPaused(false)}>
              Resume game
            </button>
            {restartControl}
            <Link to={leave} state={{ play: true }} className="text-link">
              {onDevice ? 'Leave for offline play' : 'Leave for the levels'}
            </Link>
          </div>
        )}
      </div>

      <div className="play-note">
        {/* One line at a time: the connection matters more while it is down. */}
        <p role="status" className={connectionMessage(game) ? 'visually-hidden' : undefined}>
          {boardMessage(game, facts.mistakeLimit)}
        </p>
        {onDevice && !over && !boardMessage(game, facts.mistakeLimit) && (
          <p className="connection">No hints offline.</p>
        )}
        <p role="status" className="connection">
          {connectionMessage(game)}
        </p>
        {game.connection === 'retrying' && (
          <button type="button" onClick={sync.retryNow}>
            Try now
          </button>
        )}
        {restartError !== null && <p role="alert">{friendlyMessage(restartError)}</p>}
      </div>

      {game.halted === 'not-found' || game.halted === 'refused' ? (
        <div className="play-controls result result-bad" role="alert">
          {game.halted === 'not-found' ? (
            <>
              <p>This game is not available any more.</p>
              <Link to={onDevice ? '/offline' : '/levels'} className="text-link">
                {onDevice ? 'Go to offline play' : 'Go to the levels'}
              </Link>
            </>
          ) : (
            <>
              <p>The server refused the request. Reload the page, or try again.</p>
              <button type="button" onClick={sync.retryNow}>
                Try again
              </button>
            </>
          )}
        </div>
      ) : over ? (
        <div className="play-controls">
          <ResultPanel
            facts={facts}
            game={game}
            info={info}
            wasOver={wasOver}
            offline={offline}
            restarting={restarting}
            onRestart={() => void restart()}
          />
        </div>
      ) : (
        <>
          {facts.showMistakes && !onDevice && (
            <HintPanel
              hint={hint}
              view={view}
              onView={(next) => setShown({ ...next, of: hint })}
              pending={playable && game.hintPending}
              error={playable ? game.hintError : null}
              warning={warning}
              onAccept={() => {
                setAsking(false)
                sync.requestHint()
              }}
              onClose={closeHint}
            />
          )}
          <div className="play-controls">
            <Controls
              input={input}
              remaining={remainingCounts(game.board)}
              disabled={!playable}
              onHint={facts.showMistakes && !onDevice ? askForHint : undefined}
            />
          </div>
          {!game.paused && <div className="play-extra">{restartControl}</div>}
        </>
      )}
    </div>
  )
}
