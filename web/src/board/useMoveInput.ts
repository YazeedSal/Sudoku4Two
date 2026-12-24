import { useState } from 'react'
import type { BoardState, CellIndex, Digit, MoveAction } from '../contract/rest'
import { applyAction, digitAction, emptyHistory, record, redo, undo } from './moves'

interface Options {
  board: BoardState
  selected: CellIndex | null
  /** Receives every move, in order. Must apply them one after another. */
  send: (action: MoveAction) => void
  /** False once the game is over: no more moves. */
  active: boolean
}

/** Notes mode and undo history. Both start empty; remount (by key) for a new game. */
export function useMoveInput({ board, selected, send, active }: Options) {
  const [notesMode, setNotesMode] = useState(false)
  const [history, setHistory] = useState(emptyHistory)

  function play(action: MoveAction) {
    if (!active || applyAction(board, action) === board) return
    setHistory(record(history, board, action))
    send(action)
  }

  function step(travel: typeof undo) {
    if (!active) return
    const result = travel(history, board)
    setHistory(result.history)
    result.actions.forEach(send)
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
