import { useEffect, type RefObject } from 'react'
import type { CellIndex } from '../contract/rest'
import { columnOf, rowOf } from './cells'
import type { MoveInput } from './useMoveInput'

interface Options {
  /** The part of the page that owns these keys: the board and its controls. */
  area: RefObject<HTMLElement | null>
  selected: CellIndex | null
  onSelect: (cell: CellIndex) => void
  input: MoveInput
}

function arrowTarget(key: string, cell: CellIndex): CellIndex | null {
  switch (key) {
    case 'ArrowUp':
      return rowOf(cell) > 0 ? cell - 9 : cell
    case 'ArrowDown':
      return rowOf(cell) < 8 ? cell + 9 : cell
    case 'ArrowLeft':
      return columnOf(cell) > 0 ? cell - 1 : cell
    case 'ArrowRight':
      return columnOf(cell) < 8 ? cell + 1 : cell
    case 'Home':
      return cell - columnOf(cell)
    case 'End':
      return cell - columnOf(cell) + 8
    default:
      return null
  }
}

export function useBoardKeys({ area, selected, onSelect, input }: Options) {
  useEffect(() => {
    function handle(event: KeyboardEvent) {
      const target = event.target as Node
      // Keys typed elsewhere on the page are left alone. The body has focus after a click
      // on empty space, or on a button in browsers that do not focus buttons.
      if (target !== document.body && !area.current?.contains(target)) return
      if (event.altKey) return
      const key = event.key.toLowerCase()

      if (event.ctrlKey || event.metaKey) {
        if (key === 'z') {
          if (event.shiftKey) input.redo()
          else input.undo()
        } else if (key === 'y' && event.ctrlKey && !event.shiftKey) {
          input.redo()
        } else {
          return
        }
      } else if (/^[1-9]$/.test(key)) {
        input.enterDigit(Number(key))
      } else if (key === '0' || key === 'backspace' || key === 'delete') {
        input.erase()
      } else if (key === 'n') {
        input.toggleNotes()
      } else {
        const next = arrowTarget(event.key, selected ?? 0)
        if (next === null || (target === document.body && selected === null)) return
        onSelect(selected === null ? 0 : next)
      }
      event.preventDefault()
    }
    window.addEventListener('keydown', handle)
    return () => window.removeEventListener('keydown', handle)
  })
}
