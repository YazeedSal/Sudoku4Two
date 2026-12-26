import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { Board } from '../board/Board'
import { remainingCounts } from '../board/cells'
import { Controls } from '../board/Controls'
import { useBoardKeys } from '../board/useBoardKeys'
import { useMoveInput } from '../board/useMoveInput'
import type { BoardState, CellIndex, Standings } from '../contract/rest'
import { DIFFICULTY_NAMES } from '../game/format'
import { usePageTitle } from '../layout/usePageTitle'
import { focusOnShow } from '../pages/focusOnShow'
import { getStandings } from './calls'
import { standingsEvery } from './every'
import { countdown } from './format'
import type { PlaySnapshot, PlaySync } from './playSync'
import { usePlay } from './usePlay'
import { usePoll } from './usePoll'
import { useServerNow } from './useServerNow'

/** How long the word about a finished puzzle stays over the next one. */
export const TOAST_MS = 1_800

const EMPTY: BoardState = {
  puzzle: '0'.repeat(81),
  grid: '0'.repeat(81),
  notes: Array<number>(81).fill(0),
  wrong_cells: [],
}

function connectionMessage(play: PlaySnapshot): string {
  if (play.full) return 'Too many moves are waiting. Please wait for the connection.'
  if (play.connection === 'retrying') {
    if (play.skipping) return 'Offline. The skip is sent when you are back.'
    return play.pending > 0 ? 'Offline. Your moves are kept.' : 'Offline. Trying again.'
  }
  if (play.connection === 'slow') return 'Slow connection. Saving.'
  return ''
}

/** Said only when a mark is passed, not all the time. */
function useTimeLeftNotice(left: number, running: boolean) {
  const [notice, setNotice] = useState('')
  const before = useRef<number | null>(null)
  useEffect(() => {
    const previous = before.current
    before.current = running ? left : null
    if (previous === null || !running) return
    for (const [mark, words] of [
      [10 * 60_000, '10 minutes left.'],
      [60_000, '1 minute left.'],
    ] as const) {
      if (previous > mark && left <= mark) setNotice(words)
    }
  }, [left, running])
  return notice
}

/** A short word about the puzzle just left. The next one is already playable under it. */
function useToast(number: number | null, solved: number) {
  const [toast, setToast] = useState('')
  const before = useRef({ number, solved })
  useEffect(() => {
    const previous = before.current
    before.current = { number, solved }
    if (previous.number === null || number === null || number <= previous.number) return
    setToast(
      `${solved > previous.solved ? 'Solved!' : 'Skipped.'} Here is puzzle ${number}.`,
    )
  }, [number, solved])
  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(''), TOAST_MS)
    return () => clearTimeout(timer)
  }, [toast])
  return toast
}

function Result({
  play,
  standings,
  tournamentId,
}: {
  play: PlaySnapshot
  standings: Standings | null
  tournamentId: string
}) {
  const you = standings?.you ?? null
  const cancelled = play.status === 'cancelled'
  const notice = standings?.review_notice ?? play.reviewNotice
  return (
    <section className="result" aria-labelledby="result-title">
      <h2 id="result-title" tabIndex={-1} ref={focusOnShow}>
        {cancelled ? 'Tournament cancelled' : 'Time is up'}
      </h2>
      {!cancelled && (
        <>
          <dl className="stats">
            <div>
              <dt>Solved</dt>
              <dd>{play.solved}</dd>
            </div>
            {you?.place != null && (
              <div>
                <dt>Place</dt>
                <dd>
                  {you.place} of {standings!.participant_count}
                </dd>
              </div>
            )}
          </dl>
          <div role="status">
            {play.pending > 0 && <p>Checking whether your last moves counted.</p>}
            {play.late > 0 && (
              <p>
                <strong>
                  {play.late === 1 ? '1 move' : `${play.late} moves`} arrived after the end and
                  did not count.
                </strong>
              </p>
            )}
            {notice && <p>{notice}</p>}
          </div>
          {standings && !standings.final && <p>Places can still change for a moment.</p>}
          {!notice && play.solved > 0 && (
            <p className="hint">XP is added to your account when the results are final.</p>
          )}
        </>
      )}
      <div className="result-actions">
        <Link to={`/tournaments/${tournamentId}`} className="button-link">
          See the standings
        </Link>
      </div>
    </section>
  )
}

export function PlayView({ sync }: { sync: PlaySync }) {
  const play = usePlay(sync)
  const now = useServerNow(250)
  const tournamentId = sync.tournamentId
  const [picked, setPicked] = useState<{ number: number | null; cell: CellIndex } | null>(null)
  const [asking, setAsking] = useState<number | null>(null)
  const area = useRef<HTMLDivElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const skipButton = useRef<HTMLButtonElement>(null)

  const upcoming = play.status === 'upcoming'
  const over = !upcoming && (play.status !== 'running' || now >= play.endsAt)
  const left = Math.max(0, play.endsAt - now)
  const frozen = !over && play.lockedUntil !== null && now < play.lockedUntil
  const skipWait = play.skipAt === null ? 0 : Math.max(0, play.skipAt - now)
  const number = play.number
  const selected = picked && picked.number === number ? picked.cell : null
  const confirming = asking !== null && asking === number && !over && !play.allSolved
  const playable =
    !over && !upcoming && !frozen && !play.skipping && !play.allSolved && !play.halted && !confirming

  const input = useMoveInput({
    board: play.board ?? EMPTY,
    boardId: number,
    selected,
    send: (action) => sync.move(number!, action),
    restore: (targets) => sync.restore(number!, targets),
    isWrong: sync.isWrong,
    active: playable && number !== null,
  })
  const select = (cell: CellIndex) => setPicked({ number, cell })
  useBoardKeys({ area, selected, onSelect: select, input })

  usePageTitle(number === null ? 'Tournament' : `Puzzle ${number}`)

  const standings = usePoll(
    (signal) => getStandings(tournamentId, signal),
    // While playing only the own place is shown: no need to ask often.
    (s) => (s?.status === 'running' ? 15_000 : standingsEvery(s)),
  )
  const { refresh: askStandings } = standings
  const seen = useRef(`${play.solved}/${over}`)
  useEffect(() => {
    const next = `${play.solved}/${over}`
    if (seen.current === next) return
    seen.current = next
    askStandings()
  }, [play.solved, over, askStandings])

  // At the start and the end the server is asked until it agrees. While waiting it is asked
  // now and then as well: the host may start early. A hidden tab asks nothing.
  const due = (upcoming && now >= play.startsAt) || (play.status === 'running' && over)
  const every = due ? 2_000 : upcoming ? 5_000 : null
  useEffect(() => {
    if (every === null) return
    const ask = () => {
      if (document.visibilityState !== 'hidden') sync.refresh()
    }
    if (every === 2_000) ask()
    const timer = setInterval(ask, every)
    return () => clearInterval(timer)
  }, [every, sync])

  useEffect(() => {
    // The heading that had the focus while loading is gone.
    if (document.activeElement === document.body) heading.current?.focus()
  }, [upcoming])

  const wasConfirming = useRef(false)
  useEffect(() => {
    if (wasConfirming.current && !confirming) {
      if (skipButton.current && !skipButton.current.disabled) skipButton.current.focus()
      else heading.current?.focus()
    }
    wasConfirming.current = confirming
  }, [confirming])

  const timeNotice = useTimeLeftNotice(left, play.status === 'running')
  const toast = useToast(number, play.solved)
  const [wasFrozen, setWasFrozen] = useState(false)
  if (frozen && !wasFrozen) setWasFrozen(true)

  const place = standings.data?.you?.place
  const connection = connectionMessage(play)

  if (upcoming) {
    return (
      <div className="page">
        <h1 tabIndex={-1} ref={heading}>
          Get ready
        </h1>
        <p className="big-time">
          {now < play.startsAt ? (
            <>
              Starts in <span role="timer">{countdown(play.startsAt - now)}</span>
            </>
          ) : (
            'Starting now.'
          )}
        </p>
        <p>The first puzzle appears here by itself.</p>
        <p role="status">{connection}</p>
        <Link to={`/tournaments/${tournamentId}`} className="text-link">
          Back to the tournament
        </Link>
      </div>
    )
  }

  const halted = play.halted && (
    <div className="result result-bad play-controls" role="alert">
      {play.halted === 'signed-out' && <p>You were signed out. Please sign in again.</p>}
      {play.halted === 'not-found' && <p>This tournament is not available any more.</p>}
      {play.halted === 'refused' && (
        <p>The server refused the request. Reload the page, or try again.</p>
      )}
      <button type="button" onClick={sync.retryNow}>
        Try again
      </button>
      <Link to={`/tournaments/${tournamentId}`} className="text-link">
        Back to the tournament
      </Link>
    </div>
  )

  // Opened when there is nothing left to show a board of.
  if (!play.board) {
    return (
      <div className="page">
        <h1 tabIndex={-1} ref={heading}>
          Tournament
        </h1>
        {halted ||
          (over ? (
            <Result play={play} standings={standings.data} tournamentId={tournamentId} />
          ) : (
            <>
              <p>{play.allSolved ? 'You solved every puzzle!' : 'Loading your puzzle.'}</p>
              <Link to={`/tournaments/${tournamentId}`} className="button-link">
                See the standings
              </Link>
            </>
          ))}
      </div>
    )
  }

  return (
    <div
      className={['play-page cup-play', over && 'play-over', frozen && 'cup-frozen']
        .filter(Boolean)
        .join(' ')}
      ref={area}
    >
      <div className="play-bar">
        <p className="counter">
          <span>
            Solved <strong>{play.solved}</strong>
          </span>
          {place != null && (
            <span>
              Place <strong>{place}</strong> of {standings.data!.participant_count}
            </span>
          )}
          <Link to={`/tournaments/${tournamentId}`}>Standings</Link>
        </p>
        <h1 tabIndex={-1} ref={heading}>
          {play.allSolved
            ? 'All solved'
            : number === null
              ? 'Tournament'
              : `Puzzle ${number}`}
          {!play.allSolved && play.difficulty && (
            <span className="difficulty"> {DIFFICULTY_NAMES[play.difficulty]}</span>
          )}
        </h1>
        {!over && (
          <span className="clock" role="timer" aria-label="Time left">
            {countdown(left)}
          </span>
        )}
        {!over && !play.allSolved && !play.halted && (
          <button
            type="button"
            ref={skipButton}
            className="skip-button"
            aria-label={
              skipWait > 0
                ? `Skip puzzle, possible again in ${Math.ceil(skipWait / 60_000)} minutes`
                : 'Skip puzzle'
            }
            disabled={frozen || play.skipping || skipWait > 0 || number === null}
            onClick={() => setAsking(number)}
          >
            {skipWait > 0 ? `Skip ${countdown(skipWait)}` : 'Skip'}
          </button>
        )}
      </div>

      <div className="play-board">
        <Board board={play.board} selected={selected} onSelect={select} />
        <p className="toast" role="status">
          {toast && <span>{toast}</span>}
        </p>
        {confirming && (
          <div
            className="cover"
            role="group"
            aria-label="Skip this puzzle?"
            onKeyDown={(e) => e.key === 'Escape' && setAsking(null)}
          >
            <p className="cover-title">Skip this puzzle?</p>
            <p>It counts for nothing, and you cannot skip again for 10 minutes.</p>
            <button
              type="button"
              className="primary"
              onClick={() => {
                setAsking(null)
                sync.skip(number!)
              }}
            >
              Yes, skip it
            </button>
            <button type="button" ref={focusOnShow} onClick={() => setAsking(null)}>
              Keep solving
            </button>
          </div>
        )}
      </div>

      <div className="play-note">
        {frozen && (
          <p className="freeze" aria-hidden="true">
            Wrong digit. Wait {Math.ceil((play.lockedUntil! - now) / 1000)} s.
          </p>
        )}
        <p role="status" className="visually-hidden">
          {frozen
            ? 'Wrong digit. You are frozen for 10 seconds.'
            : wasFrozen && !over
              ? 'You can play again.'
              : ''}
        </p>
        <p role="status" className="visually-hidden">
          {timeNotice}
        </p>
        <p role="status" className="connection">
          {connection ||
            (play.moved && !over
              ? 'You are on another puzzle now. The last moves were not used.'
              : play.skipping
                ? 'Skipping.'
                : '')}
        </p>
        {play.connection === 'retrying' && (
          <button type="button" onClick={sync.retryNow}>
            Try now
          </button>
        )}
      </div>

      {halted ||
        (over ? (
          <div className="play-controls">
            <Result play={play} standings={standings.data} tournamentId={tournamentId} />
          </div>
        ) : play.allSolved ? (
          <div className="play-controls">
            <section className="result" aria-labelledby="done-title">
              <h2 id="done-title" tabIndex={-1} ref={focusOnShow}>
                You solved every puzzle!
              </h2>
              <p>There is nothing left to solve. Your place is settled when the time is up.</p>
              <Link to={`/tournaments/${tournamentId}`} className="button-link">
                See the standings
              </Link>
            </section>
          </div>
        ) : (
          <div className="play-controls">
            <Controls
              input={input}
              remaining={remainingCounts(play.board)}
              disabled={!playable}
            />
          </div>
        ))}
    </div>
  )
}
