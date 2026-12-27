import { useEffect, useRef } from 'react'
import type { BoardState, CellIndex } from '../contract/rest'
import { arePeers, columnOf, DIGITS, digitAt, isGiven, noteBit, noteDigits, rowOf } from './cells'
import './board.css'

export type EnteredBy = 'self' | 'partner'

/** What a hint says about a cell. */
export interface CellMark {
  /** Among the cells to look at. */
  area?: boolean
  /** One of the cells the step rests on. */
  key?: boolean
  /** Digits ruled out here. */
  remove?: number[]
  /** A digit goes here. */
  place?: number
}

interface Props {
  board: BoardState
  selected: CellIndex | null
  onSelect: (cell: CellIndex) => void
  /** Where the other person on a shared board is. */
  partnerCell?: CellIndex | null
  /** Who entered the digit in each cell of a shared board, by cell index. */
  enteredBy?: ReadonlyArray<EnteredBy | null>
  marks?: ReadonlyMap<CellIndex, CellMark>
}

const ROWS = Array.from({ length: 9 }, (_, row) => row)
const COLUMNS = ROWS

/** Draws a board and reports which cell is chosen. It knows no rules. */
export function Board({ board, selected, onSelect, partnerCell = null, enteredBy, marks }: Props) {
  const grid = useRef<HTMLDivElement>(null)
  const selectedDigit = selected === null ? 0 : digitAt(board.grid, selected)

  // Focus follows the selection while the grid has focus (arrow keys).
  useEffect(() => {
    if (selected === null || !grid.current?.contains(document.activeElement)) return
    grid.current.querySelector<HTMLElement>(`[data-cell="${selected}"]`)?.focus()
  }, [selected])

  function renderCell(cell: CellIndex) {
    const digit = digitAt(board.grid, cell)
    const notes = digit === 0 ? board.notes[cell] : 0
    const given = isGiven(board, cell)
    const wrong = board.wrong_cells.includes(cell)
    const author = digit !== 0 && !given ? enteredBy?.[cell] : null
    const isSelected = cell === selected
    const isPartner = cell === partnerCell
    const mark = marks?.get(cell)

    const label = [`Row ${rowOf(cell) + 1}`, `column ${columnOf(cell) + 1}`]
    if (digit !== 0) label.push(String(digit))
    else label.push('empty')
    if (notes) label.push(`notes ${noteDigits(notes).join(' ')}`)
    if (given) label.push('given')
    if (wrong) label.push('wrong')
    if (author === 'partner') label.push('entered by partner')
    if (isPartner) label.push('partner is here')
    if (mark?.area) label.push('hint: look here')
    if (mark?.key) label.push('hint: key cell')
    if (mark?.remove) label.push(`hint: rule out ${mark.remove.join(' and ')}`)
    if (mark?.place) label.push(`hint: put ${mark.place} here`)

    const classes = [
      'cell',
      given ? 'cell-given' : 'cell-open',
      selected !== null && arePeers(selected, cell) && 'cell-peer',
      selectedDigit !== 0 && digit === selectedDigit && 'cell-same',
      isSelected && 'cell-selected',
      wrong && 'cell-wrong',
      author === 'partner' && 'cell-by-partner',
      isPartner && 'cell-partner',
      mark?.area && 'hint-area',
    ]

    return (
      <div
        key={cell}
        role="gridcell"
        data-cell={cell}
        className={classes.filter(Boolean).join(' ')}
        tabIndex={cell === (selected ?? 0) ? 0 : -1}
        aria-label={label.join(', ')}
        aria-selected={isSelected}
        aria-readonly={given || undefined}
        onClick={(event) => {
          event.currentTarget.focus()
          onSelect(cell)
        }}
        onFocus={() => onSelect(cell)}
      >
        {digit !== 0 && (
          <span className="digit" key={digit} aria-hidden="true">
            {digit}
          </span>
        )}
        {mark?.key && <span className="hint-frame" aria-hidden="true" />}
        {mark?.place && <span className="hint-place" aria-hidden="true" />}
        {mark?.remove && (
          <span className="hint-remove" aria-hidden="true">
            ✕{mark.remove.join('')}
          </span>
        )}
        {notes !== 0 && (
          <span className="notes" aria-hidden="true">
            {DIGITS.map((note) => (
              <span key={note} className={note === selectedDigit ? 'note-same' : undefined}>
                {notes & noteBit(note) ? note : ''}
              </span>
            ))}
          </span>
        )}
      </div>
    )
  }

  return (
    <div className="board" role="grid" aria-label="Sudoku board" ref={grid}>
      {ROWS.map((row) => (
        <div className="board-row" role="row" key={row}>
          {COLUMNS.map((column) => renderCell(row * 9 + column))}
        </div>
      ))}
    </div>
  )
}
