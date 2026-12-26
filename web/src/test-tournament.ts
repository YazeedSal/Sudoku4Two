// A stand-in for one tournament on the server, following the rules of contract/README.md.
// Its clock may differ from the browser's by `skew`.
import { digitAt } from './board/cells'
import { applyAction } from './board/moves'
import type {
  BoardState,
  SkipPuzzleRequest,
  Standings,
  Tournament,
  TournamentMoveRequest,
  TournamentMoveResponse,
  TournamentPlay,
  TournamentStatus,
} from './contract/rest'
import { SAMPLES } from './practice/samples'
import { fail, ok, type Reply } from './test-server'

export const ID = 't1'
export const BASE = `/api/tournaments/${ID}`

/** The puzzle at a number, from 1. */
export const sample = (number: number) => SAMPLES[(number - 1) % SAMPLES.length]
export const emptiesOf = (number: number) =>
  [...sample(number).puzzle].flatMap((digit, cell) => (digit === '0' ? [cell] : []))
export const rightAt = (number: number, cell: number) => Number(sample(number).solution[cell])
export const wrongAt = (number: number, cell: number) => (rightAt(number, cell) % 9) + 1

export interface Options {
  skew?: number
  /** Milliseconds from now, by the server's clock. */
  startsIn?: number
  length?: number
  puzzles?: number
  kind?: 'public' | 'private'
  joined?: boolean
  host?: boolean
  /** Empty cells left on the first puzzle. */
  left?: number
}

export function fakeTournament(options: Options = {}) {
  const { skew = 0, puzzles = 10, kind = 'private', left } = options
  const now = () => Date.now() + skew
  const iso = (ms: number) => new Date(ms).toISOString()
  let startsAt = now() + (options.startsIn ?? -60_000)
  let endsAt = startsAt + (options.length ?? 30 * 60_000)
  let joined = options.joined ?? true
  let cancelled = false
  let number = 1
  let solved = 0
  let seq = 0
  let mistakes = 0
  let lockedUntil = 0
  let skipAt = 0
  let board = fresh(1)
  if (left !== undefined) {
    const keep = new Set(emptiesOf(1).slice(-left))
    const grid = [...sample(1).solution].map((d, i) => (keep.has(i) ? '0' : d)).join('')
    board = { ...board, grid }
  }
  const done = new Map<string, { key: string; answer: TournamentMoveResponse }>()

  function fresh(n: number): BoardState {
    const { puzzle } = sample(n)
    return { puzzle, grid: puzzle, notes: Array<number>(81).fill(0), wrong_cells: [] }
  }

  const status = (): TournamentStatus =>
    cancelled ? 'cancelled' : now() < startsAt ? 'upcoming' : now() < endsAt ? 'running' : 'ended'

  const view = (): Tournament => ({
    tournament_id: ID,
    name: 'Friday night',
    kind,
    difficulty: 'mix',
    status: status(),
    starts_at: iso(startsAt),
    ends_at: iso(endsAt),
    join_closes_at: iso(endsAt - 5 * 60_000),
    participant_count: 3,
    joined,
    is_host: options.host ?? false,
    join_code: kind === 'private' && (joined || options.host) ? 'ABC234' : null,
    results_final: status() === 'ended',
    server_time: iso(now()),
  })

  function play(): TournamentPlay {
    const running = status() === 'running'
    const all = running && number > puzzles
    return {
      tournament_id: ID,
      status: status(),
      starts_at: iso(startsAt),
      ends_at: iso(endsAt),
      server_time: iso(now()),
      solved_count: solved,
      puzzle:
        running && !all
          ? { number, difficulty: 'easy', seq, mistakes, board: structuredClone(board) }
          : null,
      all_solved: all,
      locked_until: running && lockedUntil > now() ? iso(lockedUntil) : null,
      skip_available_at: skipAt > now() ? iso(skipAt) : null,
      review_notice: null,
    }
  }

  function advance() {
    number += 1
    seq = 0
    mistakes = 0
    board = fresh(number)
  }

  const refuse = (code: Parameters<typeof fail>[1]) => fail(409, code)

  function move(body: unknown): Reply {
    const { move_id, puzzle_number, action } = body as TournamentMoveRequest
    const key = JSON.stringify([puzzle_number, action])
    const earlier = done.get(move_id)
    if (earlier) {
      return earlier.key === key
        ? ok({ ...earlier.answer, play: play() })
        : refuse('move_id_reused')
    }
    if (status() !== 'running') return refuse('tournament_not_running')
    if (puzzle_number !== number) return refuse('wrong_puzzle')
    if (lockedUntil > now()) return refuse('penalty')
    const { cell } = action
    const { solution, puzzle } = sample(number)
    if (puzzle[cell] !== '0') return refuse('given_cell')
    if (action.kind === 'toggle_note' && digitAt(board.grid, cell) !== 0) {
      return refuse('cell_filled')
    }
    const next = applyAction(board, action)
    const wrong = (i: number) => {
      const digit = digitAt(next.grid, i)
      return digit !== 0 && digit !== Number(solution[i])
    }
    if (next !== board && action.kind === 'set' && wrong(cell)) {
      mistakes += 1
      lockedUntil = now() + 10_000
    }
    const changed = next.notes.flatMap((mask, i) =>
      mask !== board.notes[i] || next.grid[i] !== board.grid[i] ? [i] : [],
    )
    board = { ...next, wrong_cells: [...next.grid].flatMap((_, i) => (wrong(i) ? [i] : [])) }
    seq += 1
    const answer: Omit<TournamentMoveResponse, 'play'> = {
      move_id,
      puzzle_number,
      seq,
      changes: changed.map((i) => ({
        cell: i,
        digit: digitAt(board.grid, i),
        notes: board.notes[i],
        wrong: wrong(i),
      })),
      solved: board.grid === solution,
    }
    if (answer.solved) {
      solved += 1
      advance()
    }
    const full = { ...answer, play: play() }
    done.set(move_id, { key, answer: full })
    return ok(full)
  }

  function skip(body: unknown): Reply {
    const { puzzle_number } = body as SkipPuzzleRequest
    if (puzzle_number >= number) {
      if (status() !== 'running') return refuse('tournament_not_running')
      if (puzzle_number !== number) return refuse('wrong_puzzle')
      if (lockedUntil > now()) return refuse('penalty')
      if (skipAt > now()) return refuse('skip_not_ready')
      skipAt = now() + 10 * 60_000
      advance()
    }
    return ok(play())
  }

  function standings(): Standings {
    const started = status() === 'running' || status() === 'ended'
    const mine = { place: 2, display_name: 'sam', solved, last_solve_ms: null, you: true }
    const other = { place: 1, display_name: 'kim', solved: 9, last_solve_ms: 5_000, you: false }
    return {
      tournament_id: ID,
      status: status(),
      final: status() === 'ended',
      participant_count: 3,
      top: started ? [other, mine] : [],
      you: started && joined ? mine : null,
      review_notice: null,
    }
  }

  return {
    play,
    view,
    move,
    skip,
    number: () => number,
    board: () => board,
    /** Changes the game behind the client's back, as another tab would. */
    skipElsewhere: () => advance(),
    endIn: (ms: number) => void (endsAt = now() + ms),
    routes: {
      [`GET ${BASE}`]: () => ok(view()),
      [`GET ${BASE}/play`]: () => (joined ? ok(play()) : fail(404, 'not_found')),
      [`POST ${BASE}/moves`]: move,
      [`POST ${BASE}/skip`]: skip,
      [`GET ${BASE}/standings`]: () => ok(standings()),
      [`POST ${BASE}/join`]: () => {
        joined = true
        return ok(view())
      },
      [`POST ${BASE}/start`]: () => {
        const length = endsAt - startsAt
        startsAt = now() + 10_000
        endsAt = startsAt + length
        return ok(view())
      },
      [`POST ${BASE}/cancel`]: () => {
        cancelled = true
        return ok(view())
      },
    },
  }
}
