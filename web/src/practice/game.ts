/** A game played entirely in the browser. It judges moves as the server does for real levels. */
import { digitAt } from '../board/cells'
import { applyAction } from '../board/moves'
import type { BoardState, MoveAction } from '../contract/rest'
import type { SamplePuzzle } from './samples'

export const MISTAKE_LIMIT = 3

export interface Game {
  board: BoardState
  solution: string
  /** Fixed when the game starts. */
  showMistakes: boolean
  mistakes: number
  status: 'active' | 'finished' | 'failed'
}

export function startGame(sample: SamplePuzzle, showMistakes: boolean): Game {
  return {
    board: {
      puzzle: sample.puzzle,
      grid: sample.puzzle,
      notes: Array<number>(81).fill(0),
      wrong_cells: [],
    },
    solution: sample.solution,
    showMistakes,
    mistakes: 0,
    status: 'active',
  }
}

export function applyMove(game: Game, action: MoveAction): Game {
  if (game.status !== 'active') return game
  let board = applyAction(game.board, action)
  if (board === game.board) return game

  let { mistakes } = game
  const wrong = action.kind === 'set' && digitAt(game.solution, action.cell) !== action.digit
  if (wrong && game.showMistakes) {
    mistakes += 1
    board = { ...board, wrong_cells: [...board.wrong_cells, action.cell] }
  }

  let status: Game['status'] = 'active'
  if (game.showMistakes && mistakes >= MISTAKE_LIMIT) status = 'failed'
  else if (board.grid === game.solution) status = 'finished'

  return { ...game, board, mistakes, status }
}

export const isFullButWrong = (game: Game) =>
  game.status === 'active' && !game.board.grid.includes('0')
