// A stand-in for one solo game on the server, following the rules of contract/README.md.
import { digitAt } from './board/cells'
import { applyAction } from './board/moves'
import type {
  MoveAction,
  SoloGame,
  SoloHint,
  SoloMoveRequest,
  SoloMoveResponse,
  XpGain,
} from './contract/rest'
import { SAMPLES } from './practice/samples'
import { fail, ok, type Reply } from './test-server'

export const { puzzle, solution } = SAMPLES[0]
export const empties = [...puzzle].flatMap((digit, cell) => (digit === '0' ? [cell] : []))
export const right = (cell: number) => Number(solution[cell])
export const wrong = (cell: number, offset = 0) => ((right(cell) + offset) % 9) + 1

export const set = (cell: number, digit: number): MoveAction => ({ kind: 'set', cell, digit })

export function fakeGame(
  options: { showMistakes?: boolean; grid?: string; gameId?: string; xp?: XpGain } = {},
) {
  const { showMistakes = true, gameId = 'g1' } = options
  const done = new Map<string, { action: string; answer: SoloMoveResponse }>()
  let mistakes = 0
  let state: SoloGame = {
    game_id: gameId,
    level_id: 'L3',
    difficulty: 'easy',
    status: 'active',
    paused: false,
    seq: 0,
    board: {
      puzzle,
      grid: options.grid ?? puzzle,
      notes: Array<number>(81).fill(0),
      wrong_cells: [],
    },
    show_mistakes: showMistakes,
    mistake_limit: showMistakes ? 3 : null,
    mistakes: showMistakes ? 0 : null,
    filled_cells: 0,
    elapsed_ms: 0,
    hints_used: 0,
    started_at: '2026-12-26T10:00:00Z',
    result: null,
    xp: null,
  }

  const filled = () =>
    [...state.board.grid].filter((d, cell) => d !== '0' && puzzle[cell] === '0').length
  const refuse = (code: Parameters<typeof fail>[1]) => fail(409, code)
  const view = (): SoloGame => ({ ...state, filled_cells: filled() })

  function end(status: 'finished' | 'failed' | 'abandoned') {
    state = {
      ...state,
      status,
      paused: false,
      xp: status === 'finished' ? (options.xp ?? null) : null,
      result: {
        player_id: 'p1',
        outcome: status === 'finished' ? 'solved' : status,
        duration_ms: status === 'finished' ? state.elapsed_ms : null,
        filled_cells: filled(),
        mistakes: showMistakes ? mistakes : null,
      },
    }
  }

  function move(body: unknown): Reply {
    const { move_id, action } = body as SoloMoveRequest
    const earlier = done.get(move_id)
    if (earlier) {
      if (earlier.action !== JSON.stringify(action)) return refuse('move_id_reused')
      const { status, mistakes: now, result } = state
      return ok({
        ...earlier.answer,
        status,
        mistakes: now,
        result,
        filled_cells: filled(),
      })
    }
    if (state.status !== 'active') return refuse('game_not_active')
    if (state.paused) return refuse('game_paused')
    const { cell } = action
    if (puzzle[cell] !== '0') return refuse('given_cell')
    if (action.kind === 'toggle_note' && digitAt(state.board.grid, cell) !== 0) {
      return refuse('cell_filled')
    }
    const before = state.board
    const next = applyAction(before, action)
    const isWrong = (i: number) => {
      const digit = digitAt(next.grid, i)
      return digit !== 0 && digit !== right(i)
    }
    if (next !== before && action.kind === 'set' && isWrong(cell)) mistakes += 1
    const changed = next.notes.flatMap((mask, i) =>
      mask !== before.notes[i] || next.grid[i] !== before.grid[i] ? [i] : [],
    )
    state = {
      ...state,
      seq: state.seq + 1,
      mistakes: showMistakes ? mistakes : null,
      elapsed_ms: state.elapsed_ms + 1000,
      board: {
        ...next,
        wrong_cells: showMistakes ? next.grid.split('').flatMap((_, i) => (isWrong(i) ? [i] : [])) : [],
      },
    }
    if (showMistakes && mistakes >= 3) end('failed')
    else if (state.board.grid === solution) end('finished')
    const answer: SoloMoveResponse = {
      move_id,
      seq: state.seq,
      changes: changed.map((i) => ({
        cell: i,
        digit: digitAt(state.board.grid, i),
        notes: state.board.notes[i],
        wrong: showMistakes && isWrong(i),
      })),
      mistakes: state.mistakes,
      filled_cells: filled(),
      status: state.status,
      elapsed_ms: state.elapsed_ms,
      result: state.result,
      xp: state.xp,
    }
    done.set(move_id, { action: JSON.stringify(action), answer })
    return ok(answer)
  }

  function setPaused(paused: boolean): Reply {
    if (state.status !== 'active') return refuse('game_not_active')
    state = { ...state, paused }
    return ok(view())
  }

  /** A hint as the server would shape it: the first empty cell, counted once per grid. */
  let hinted: string | null = null
  function hint(): Reply {
    if (state.status !== 'active') return refuse('game_not_active')
    if (!showMistakes) return refuse('hints_off')
    if (state.paused) return refuse('game_paused')
    const { grid } = state.board
    if (hinted !== grid) {
      hinted = grid
      state = { ...state, hints_used: state.hints_used + 1 }
    }
    const cell = grid.indexOf('0')
    const answer: SoloHint = {
      kind: 'logic',
      seq: state.seq,
      grid,
      hints_used: state.hints_used,
      steps: [
        {
          technique: 'hidden_single',
          name: 'Hidden single',
          where: 'Look at box 1.',
          why: 'It can only go here.',
          action: `Put ${right(cell)} in the cell.`,
          area: [cell],
          cells: [cell],
          remove: [],
          place: { cell, digit: right(cell) },
        },
      ],
    }
    return ok(answer)
  }

  const get = () => ok(view())
  const pause = () => setPaused(true)
  const resume = () => setPaused(false)

  return {
    view,
    move,
    get,
    pause,
    resume,
    hint,
    /** Changes the game behind the client's back, as another device would. */
    elsewhere: (action: MoveAction) => move({ move_id: `other-${state.seq}`, action }),
    pauseElsewhere: () => void (state = { ...state, paused: true }),
    abandon: () => {
      done.clear()
      end('abandoned')
    },
    pass: (ms: number) => void (state = { ...state, elapsed_ms: state.elapsed_ms + ms }),
    routes: {
      [`GET /api/games/${gameId}`]: get,
      [`POST /api/games/${gameId}/moves`]: move,
      [`POST /api/games/${gameId}/pause`]: pause,
      [`POST /api/games/${gameId}/resume`]: resume,
      [`POST /api/games/${gameId}/hint`]: hint,
    },
  }
}
