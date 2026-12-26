/** A race or co-op game on screen, while it is played and after. */
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { Board } from '../board/Board'
import { columnOf, digitAt, isGiven, remainingCounts, rowOf } from '../board/cells'
import { Controls } from '../board/Controls'
import { useBoardKeys } from '../board/useBoardKeys'
import { useMoveInput } from '../board/useMoveInput'
import type { BoardState, CellIndex } from '../contract/rest'
import { DIFFICULTY_NAMES, formatTime } from '../game/format'
import { usePageTitle } from '../layout/usePageTitle'
import { announcement, isNotice } from './announce'
import type { LiveGame, Snapshot } from './game'
import { MODE_NAMES, otherName, playerNamed } from './names'
import { Bubble, ReactButton, ReactionPicker } from './Reactions'
import { discard } from './registry'
import { Result } from './Result'
import { rememberSeat } from './seats'
import { useNow } from './useNow'
import '../game/play.css'
import './live.css'

const NOTICE_MS = 5_000
/** The server's penalty: the estimate of its clock must not show more. */
const MAX_FREEZE_S = 10

const mistakesText = (count: number) => (count === 1 ? '1 mistake' : `${count} mistakes`)

function Progress({ name, filled, total }: { name: string; filled: number; total: number }) {
  return (
    <div
      className="progress"
      role="progressbar"
      aria-label={`${name}: cells filled`}
      aria-valuemin={0}
      aria-valuemax={total}
      aria-valuenow={filled}
      aria-valuetext={`${filled} of ${total}`}
    >
      <div style={{ width: `${total ? (100 * filled) / total : 0}%` }} />
    </div>
  )
}

function Racer({
  name,
  filled,
  total,
  mistakes,
  other,
  children,
}: {
  name: string
  filled: number
  total: number
  mistakes: number
  other?: boolean
  children?: ReactNode
}) {
  return (
    <div className={other ? 'racer racer-other' : 'racer'}>
      <span className="racer-name">{name}</span>
      <Progress name={name} filled={filled} total={total} />
      <span className="racer-count">
        {filled}/{total}
      </span>
      <span className="racer-mistakes">{mistakesText(mistakes)}</span>
      {children}
    </div>
  )
}

/** A line about the connection, the other player or the board: the most pressing one. */
function noteFor(snapshot: Snapshot, board: BoardState, notice: string): string {
  const { info, status, link } = snapshot
  if (status !== 'active') return ''
  const race = info?.mode === 'race'
  if (link !== 'open') {
    const kept = snapshot.pending > 0 ? ' Your moves are kept.' : ''
    return race ? `Reconnecting. Away 2 minutes loses.${kept}` : `Reconnecting.${kept}`
  }
  if (notice) return notice
  const other = playerNamed(snapshot, false)
  if (other && !other.connected) {
    const name = other.display_name
    if (race) return `${name} is disconnected, and loses after 2 minutes away.`
    return other.quit ? `${name} left. You can finish alone.` : `${name} is disconnected.`
  }
  if (snapshot.lockedUntil !== null) return ''
  if (board.wrong_cells.length > 0) return race ? '' : 'There is a wrong digit.'
  if (!board.grid.includes('0') && snapshot.pending === 0) {
    return 'The grid is full, but something is not right.'
  }
  return ''
}

/** The screen-reader text of an event that is also shown, for a few seconds. */
function useNotice(snapshot: Snapshot): string {
  const { event } = snapshot
  const shown = event && isNotice(event.kind) ? event.id : null
  const [gone, setGone] = useState<number | null>(null)
  useEffect(() => {
    if (shown === null) return
    const timer = setTimeout(() => setGone(shown), NOTICE_MS)
    return () => clearTimeout(timer)
  }, [shown])
  return shown !== null && shown !== gone ? announcement(snapshot) : ''
}

interface Props {
  game: LiveGame
  snapshot: Snapshot
  userId: string
}

export function Duel({ game, snapshot, userId }: Props) {
  const navigate = useNavigate()
  const info = snapshot.info!
  const board = snapshot.board
  const race = info.mode === 'race'
  const over = snapshot.status !== 'active'
  const frozen = !over && snapshot.lockedUntil !== null
  const [selected, setSelected] = useState<CellIndex | null>(null)
  const [confirming, setConfirming] = useState(false)
  const askedHere = useRef(false)
  const [picking, setPicking] = useState(false)
  const reactButton = useRef<HTMLButtonElement>(null)
  const closePicker = () => {
    setPicking(false)
    reactButton.current?.focus({ preventScroll: true })
  }
  const area = useRef<HTMLDivElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const now = useNow(!over)
  const notice = useNotice(snapshot)

  const playable = !over && !frozen && snapshot.link === 'open' && board !== null
  const input = useMoveInput({
    board: board ?? EMPTY_BOARD,
    selected,
    send: game.move,
    restore: game.restore,
    isWrong: game.isWrong,
    shared: race
      ? undefined
      : { stamp: game.stamp, changedSince: game.changedSince, onSkipped: game.nothingToUndo },
    active: playable,
  })
  useBoardKeys({ area, selected, onSelect: setSelected, input })

  const title = `${MODE_NAMES[info.mode]}, ${DIFFICULTY_NAMES[info.difficulty].toLowerCase()}`
  usePageTitle(title)

  useEffect(() => {
    if (document.activeElement === document.body) heading.current?.focus()
  }, [])

  // The partner sees where this player is.
  useEffect(() => game.cursor(selected), [game, selected, snapshot.status])

  // Both asked, so both go to the new room. A rematch found later waits for a press.
  const { ready } = snapshot.rematch
  function toRematch() {
    if (!ready) return
    rememberSeat(userId, ready.gameId, { mode: info.mode })
    discard(userId, game.gameId)
    navigate(`/live/${ready.gameId}`)
  }
  useEffect(() => {
    askedHere.current ||= snapshot.rematch.mine
  }, [snapshot.rematch.mine])
  useEffect(() => {
    if (ready && askedHere.current) toRematch()
    // Only when the new room appears.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready])

  if (!board) {
    return (
      <div className="page">
        <h1 tabIndex={-1}>{title}</h1>
        <Result game={game} snapshot={snapshot} onRematch={toRematch} />
      </div>
    )
  }

  const total = [...board.puzzle].filter((digit) => digit === '0').length
  const filled = [...board.grid].filter(
    (_, cell) => !isGiven(board, cell) && digitAt(board.grid, cell) !== 0,
  ).length
  const name = otherName(snapshot)
  const elapsed = over ? snapshot.elapsedMs : Math.max(0, now - (snapshot.startsAt ?? now))
  const seconds = frozen ? Math.ceil((snapshot.lockedUntil! - now) / 1000) : 0
  const left = Math.min(MAX_FREEZE_S, Math.max(1, seconds))
  const note = noteFor(snapshot, board, notice)
  const quitting = race ? 'Give up' : 'Leave'
  const pointed =
    !over && snapshot.reaction?.reaction === 'look_here' ? snapshot.reaction.cell : null

  return (
    <div className={over ? 'play-page duel play-over' : 'play-page duel'} ref={area}>
      <div className="play-bar">
        <h1 tabIndex={-1} ref={heading}>
          {title}
        </h1>
        <span className="clock" role="timer" aria-label="Time">
          {formatTime(elapsed)}
        </span>
        <ReactButton
          snapshot={snapshot}
          open={picking}
          onClick={() => setPicking(!picking)}
          buttonRef={reactButton}
        />
        {!over && (
          <button type="button" className="quit" onClick={() => setConfirming(true)}>
            {quitting}
          </button>
        )}
        <div className="players">
          {race ? (
            <>
              <Racer name="You" filled={filled} total={total} mistakes={snapshot.mistakes} />
              <Racer
                name={name}
                filled={snapshot.opponent?.filled ?? 0}
                total={total}
                mistakes={snapshot.opponent?.mistakes ?? 0}
                other
              >
                <Bubble snapshot={snapshot} />
              </Racer>
            </>
          ) : (
            <>
              <p className="team">
                <Bubble snapshot={snapshot} />
                <span>
                  With <strong className="partner-name">{name}</strong>
                </span>
                <span>
                  Team mistakes <strong>{snapshot.mistakes}</strong>
                </span>
              </p>
              <p className="legend">
                Theirs: <span className="legend-digit" aria-hidden="true">5</span>
                <span className="visually-hidden">digits are</span> slanted with a dot
              </p>
            </>
          )}
        </div>
      </div>

      <div className="play-board">
        <Board
          board={board}
          selected={selected}
          onSelect={setSelected}
          partnerCell={race || over ? null : snapshot.partnerCell}
          enteredBy={race ? undefined : snapshot.enteredBy}
        />
        {pointed !== null && (
          // Said by ReactionNews.
          <span
            className="look-here"
            key={snapshot.reaction!.id}
            aria-hidden="true"
            style={{
              left: `${(columnOf(pointed) * 100) / 9}%`,
              top: `${(rowOf(pointed) * 100) / 9}%`,
            }}
          />
        )}
        {frozen && (
          // Said once by the announcements; the seconds are not read out one by one.
          <div className="freeze">
            <div>
              <p className="cover-title">Wrong digit</p>
              <p className="freeze-left">{left}</p>
              <p>seconds until you can play</p>
            </div>
          </div>
        )}
      </div>

      <div className="play-note">
        {/* Only the connection is read out from here: the events have their own region. */}
        <p role="status">{snapshot.link !== 'open' ? note : ''}</p>
        {snapshot.link === 'open' && <p>{note}</p>}
        {snapshot.link !== 'open' && (
          <button type="button" onClick={game.retryNow}>
            Try now
          </button>
        )}
      </div>

      <div className="play-controls">
        {picking && (
          <ReactionPicker
            game={game}
            snapshot={snapshot}
            selected={selected}
            onClose={closePicker}
          />
        )}
        {/* Kept, not remounted: the result takes the focus when it first shows. */}
        <div hidden={picking}>
        {over ? (
          <Result game={game} snapshot={snapshot} onRematch={toRematch} />
        ) : confirming ? (
          <div className="confirm" role="group" aria-label={`${quitting}?`}>
            <p>
              {race
                ? `Give up? ${name} wins.`
                : 'Leave the game? Your partner can finish alone. You can come back until it ends.'}
            </p>
            <button
              type="button"
              disabled={snapshot.link !== 'open'}
              onClick={() => {
                setConfirming(false)
                if (race) game.giveUp()
                else game.leave()
              }}
            >
              Yes, {quitting.toLowerCase()}
            </button>
            <button type="button" onClick={() => setConfirming(false)} ref={(node) => node?.focus()}>
              Keep playing
            </button>
          </div>
        ) : (
          <Controls input={input} remaining={remainingCounts(board)} disabled={!playable} />
        )}
        </div>
      </div>
    </div>
  )
}

const EMPTY_BOARD: BoardState = {
  puzzle: '0'.repeat(81),
  grid: '0'.repeat(81),
  notes: Array<number>(81).fill(0),
  wrong_cells: [],
}
