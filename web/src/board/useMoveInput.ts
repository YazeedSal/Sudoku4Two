import { useState } from 'react'
import type { BoardState, CellIndex, Digit, MoveAction } from '../contract/rest'
import {
  applyAction,
  digitAction,
  emptyHistory,
  record,
  redo,
  undo,
  type IsWrong,
  type Ownership,
  type Targets,
} from './moves'

interface Options {
  board: BoardState
  selected: CellIndex | null
  /** Receives every move, in order. Must apply them one after another. */
  send: (action: MoveAction) => boolean | void
  /**
   * Takes an undo or redo as a whole, instead of its moves one by one. For a game that only
   * learns later whether a digit is wrong. Like `send`, false means it was not taken.
   */
  restore?: (targets: Targets, since: number) => boolean
  /** On a board shared with another player: what of it is theirs to keep. */
  shared?: Ownership & { onSkipped: () => void }
  /** Digits already known to be wrong, which undo and redo leave out. */
  isWrong?: IsWrong
  /** False once the game is over: no more moves. */
  active: boolean
  /** Where one board follows another: undo and redo never reach back past a change of this. */
  boardId?: unknown
}

/** Notes mode and undo history. Both start empty; remount (by key) or change `boardId`. */
export function useMoveInput(options: Options) {
  const { board, selected, send, restore, shared, isWrong, active, boardId } = options
  const [notesMode, setNotesMode] = useState(false)
  const [kept, setKept] = useState({ boardId, history: emptyHistory })
  const history = kept.boardId === boardId ? kept.history : emptyHistory
  const setHistory = (next: typeof emptyHistory) => setKept({ boardId, history: next })

  function play(action: MoveAction) {
    if (!active || applyAction(board, action) === board) return
    if (send(action) === false) return
    setHistory(record(history, board, action, shared?.stamp()))
  }

  function step(travel: typeof undo) {
    if (!active) return
    const result = travel(history, board, isWrong, shared)
    if (result.targets) {
      if (!restore) result.actions.forEach(send)
      else if (!restore(result.targets, result.since)) return
    }
    if (result.skipped) shared?.onSkipped()
    setHistory(result.history)
  }

  return {
    notesMode,
    toggleNotes: () => setNotesMode((on) => !on),
    enterDigit(digit: Digit) {
      if (selected !== null) play(digitAction(selected, digit, notesMode))
    },
    erase() {
      if (selected !== null) play({ kind: 'clear', cell: selected })
    },
    undo: () => step(undo),
    redo: () => step(redo),
    canUndo: active && history.undo.length > 0,
    canRedo: active && history.redo.length > 0,
  }
}

export type MoveInput = ReturnType<typeof useMoveInput>
