import { useEffect, useReducer, useRef, useState } from 'react'
import { Board } from '../board/Board'
import { remainingCounts } from '../board/cells'
import { Controls } from '../board/Controls'
import { useBoardKeys } from '../board/useBoardKeys'
import { useMoveInput } from '../board/useMoveInput'
import type { CellIndex } from '../contract/rest'
import { applyMove, isFullButWrong, MISTAKE_LIMIT, startGame, type Game } from './game'
import { SAMPLES, type SamplePuzzle } from './samples'
import { useShowMistakes } from './settings'
import './practice.css'

function message(game: Game): string {
  if (game.status === 'finished') return 'Solved! Every digit is in its place.'
  if (game.status === 'failed') return `That was mistake ${MISTAKE_LIMIT}. This attempt is over.`
  if (isFullButWrong(game)) return 'The grid is full, but something is not right.'
  if (game.board.wrong_cells.length > 0) {
    return `Wrong digit. Mistake ${game.mistakes} of ${MISTAKE_LIMIT}.`
  }
  return ''
}

interface PlayProps {
  sample: SamplePuzzle
  showMistakes: boolean
  onShowMistakes: (value: boolean) => void
  onRestart: () => void
  /** The button that started this attempt is gone, so the board takes the focus. */
  takeFocus: boolean
}

/** One attempt at one puzzle. Remounted for the next. */
function Play({ sample, showMistakes, onShowMistakes, onRestart, takeFocus }: PlayProps) {
  const [game, send] = useReducer(applyMove, null, () => startGame(sample, showMistakes))
  const [selected, setSelected] = useState<CellIndex | null>(null)
  const area = useRef<HTMLDivElement>(null)
  const active = game.status === 'active'
  const input = useMoveInput({ board: game.board, selected, send, active })
  useBoardKeys({ area, selected, onSelect: setSelected, input })
  useEffect(() => {
    if (takeFocus) area.current?.querySelector<HTMLElement>('[role="gridcell"][tabindex="0"]')?.focus()
  }, [takeFocus])

  const restart = (
    <button type="button" className="restart" onClick={onRestart}>
      Restart level
    </button>
  )

  return (
    <div className="play" ref={area}>
      <p className="counter">
        {game.showMistakes ? (
          <>
            Mistakes <strong>{game.mistakes}</strong> of {MISTAKE_LIMIT}
            <span className="pips" aria-hidden="true">
              {Array.from({ length: MISTAKE_LIMIT }, (_, i) => (
                <span key={i} className={i < game.mistakes ? 'pip pip-used' : 'pip'} />
              ))}
            </span>
          </>
        ) : (
          'Mistakes are hidden'
        )}
      </p>
      <div className="play-board">
        <Board board={game.board} selected={selected} onSelect={setSelected} />
      </div>
      <div className={`outcome outcome-${game.status}`}>
        <p role="status">{message(game)}</p>
        {!active && restart}
      </div>
      <div className="play-controls">
        <Controls input={input} remaining={remainingCounts(game.board)} disabled={!active} />
      </div>
      <div className="settings">
        <label className="toggle">
          <input
            type="checkbox"
            checked={showMistakes}
            onChange={(event) => onShowMistakes(event.target.checked)}
          />
          Show mistakes
        </label>
        <p className="hint" aria-live="polite">
          {showMistakes === game.showMistakes
            ? 'A change applies from your next game or restart.'
            : `This game still has mistakes ${game.showMistakes ? 'shown' : 'hidden'}. Your change applies from the next game or restart.`}
        </p>
        {active && restart}
      </div>
    </div>
  )
}

export function PracticePage() {
  const [showMistakes, setShowMistakes] = useShowMistakes()
  const [{ sample, attempt, restarted }, setRound] = useState({
    sample: SAMPLES[0],
    attempt: 0,
    restarted: false,
  })
  const start = (next: SamplePuzzle, restarted = false) =>
    setRound((round) => ({ sample: next, attempt: round.attempt + 1, restarted }))

  return (
    <section className="practice" aria-labelledby="practice-title">
      <div className="picker">
        <h1 id="practice-title" tabIndex={-1}>
          Practice
        </h1>
        <div role="group" aria-label="Choose a puzzle" className="picker-list">
          {SAMPLES.map((option) => (
            <button
              type="button"
              key={option.number}
              aria-label={`Puzzle ${option.number}`}
              aria-pressed={option === sample}
              onClick={() => {
                if (option !== sample) start(option)
              }}
            >
              {option.number}
            </button>
          ))}
        </div>
      </div>
      <Play
        key={attempt}
        sample={sample}
        showMistakes={showMistakes}
        onShowMistakes={setShowMistakes}
        onRestart={() => start(sample, true)}
        takeFocus={restarted}
      />
    </section>
  )
}
