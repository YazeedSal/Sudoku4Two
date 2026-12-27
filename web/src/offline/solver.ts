/**
 * Works out a puzzle's solution from its clues, so that a game played offline can mark
 * mistakes. Every puzzle of the bank has exactly one. The server never sends it, and
 * checks a finished grid itself.
 *
 * Backtracking over bit masks, always at the cell with the fewest candidates: milliseconds
 * on the hardest puzzles of the bank, so it needs no worker. api/tests/engine compares it
 * with the server's engine. No imports: that test runs this file in Node.
 */
const ALL = 0x1ff

const rowOf = (cell: number) => Math.floor(cell / 9)
const columnOf = (cell: number) => cell % 9
const boxOf = (cell: number) => Math.floor(cell / 27) * 3 + Math.floor((cell % 9) / 3)

const bits = (mask: number) => {
  let count = 0
  for (let rest = mask; rest; rest &= rest - 1) count++
  return count
}

/** The solved grid, or null if the clues are not 81 digits or allow none. */
export function solve(puzzle: string): string | null {
  if (!/^[0-9]{81}$/.test(puzzle)) return null
  const grid = [...puzzle].map(Number)
  const rows = Array<number>(9).fill(0)
  const columns = Array<number>(9).fill(0)
  const boxes = Array<number>(9).fill(0)
  const used = (cell: number) => rows[rowOf(cell)] | columns[columnOf(cell)] | boxes[boxOf(cell)]

  function toggle(cell: number, bit: number) {
    rows[rowOf(cell)] ^= bit
    columns[columnOf(cell)] ^= bit
    boxes[boxOf(cell)] ^= bit
  }

  for (let cell = 0; cell < 81; cell++) {
    if (grid[cell] === 0) continue
    const bit = 1 << (grid[cell] - 1)
    if (used(cell) & bit) return null
    toggle(cell, bit)
  }

  function fill(): boolean {
    let best = -1
    let choices = 0
    let fewest = 10
    for (let cell = 0; cell < 81 && fewest > 1; cell++) {
      if (grid[cell] !== 0) continue
      const free = ALL & ~used(cell)
      const count = bits(free)
      if (count < fewest) {
        best = cell
        choices = free
        fewest = count
      }
    }
    if (best < 0) return true
    for (let rest = choices; rest; rest &= rest - 1) {
      const bit = rest & -rest
      grid[best] = 32 - Math.clz32(bit)
      toggle(best, bit)
      if (fill()) return true
      toggle(best, bit)
    }
    grid[best] = 0
    return false
  }

  return fill() ? grid.join('') : null
}
