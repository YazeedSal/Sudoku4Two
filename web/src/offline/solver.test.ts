// @vitest-environment node
// Many puzzles of every difficulty are compared with the engine in api/tests/engine.
import { expect, test } from 'vitest'
import { SAMPLES } from '../practice/samples'
import { solve } from './solver'

test('solves the practice puzzles', () => {
  for (const { puzzle, solution } of SAMPLES) expect(solve(puzzle)).toBe(solution)
})

test('says so when there is nothing to solve', () => {
  const [{ puzzle, solution }] = SAMPLES
  expect(solve(solution)).toBe(solution)
  expect(solve('1')).toBeNull()
  // Two equal clues in a row.
  expect(solve(`11${puzzle.slice(2)}`)).toBeNull()
})
