import type { BoardState, CellIndex, Digit, NoteMask } from '../contract/rest'

export const DIGITS: readonly Digit[] = [1, 2, 3, 4, 5, 6, 7, 8, 9]
export const CELLS: readonly CellIndex[] = Array.from({ length: 81 }, (_, i) => i)

export const rowOf = (cell: CellIndex) => Math.floor(cell / 9)
export const columnOf = (cell: CellIndex) => cell % 9
export const boxOf = (cell: CellIndex) => Math.floor(rowOf(cell) / 3) * 3 + Math.floor(columnOf(cell) / 3)

/** Same row, column or box, not counting the cell itself. */
export const arePeers = (a: CellIndex, b: CellIndex) =>
  a !== b && (rowOf(a) === rowOf(b) || columnOf(a) === columnOf(b) || boxOf(a) === boxOf(b))

export const noteBit = (digit: Digit): NoteMask => 1 << (digit - 1)
export const noteDigits = (mask: NoteMask) => DIGITS.filter((digit) => mask & noteBit(digit))

export const digitAt = (grid: string, cell: CellIndex) => Number(grid[cell])
export const isGiven = (board: BoardState, cell: CellIndex) => board.puzzle[cell] !== '0'

export const withDigit = (grid: string, cell: CellIndex, digit: number) =>
  grid.slice(0, cell) + digit + grid.slice(cell + 1)

/** How many of each digit are still to be placed. Digits marked wrong do not count. */
export function remainingCounts(board: BoardState): number[] {
  return DIGITS.map((digit) => {
    const placed = CELLS.filter(
      (cell) => digitAt(board.grid, cell) === digit && !board.wrong_cells.includes(cell),
    ).length
    return Math.max(0, 9 - placed)
  })
}
