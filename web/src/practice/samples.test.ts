import { expect, test } from 'vitest'
import { SAMPLES } from './samples'

test('every sample solution is a full valid grid that agrees with its givens', () => {
  expect(SAMPLES.length).toBeGreaterThanOrEqual(3)
  for (const { puzzle, solution } of SAMPLES) {
    expect([...puzzle].every((d, i) => d === '0' || d === solution[i])).toBe(true)
    for (let unit = 0; unit < 9; unit++) {
      const indexes = [...Array(9).keys()]
      const row = indexes.map((i) => solution[unit * 9 + i])
      const column = indexes.map((i) => solution[i * 9 + unit])
      const box = indexes.map(
        (i) =>
          solution[(Math.floor(unit / 3) * 3 + Math.floor(i / 3)) * 9 + (unit % 3) * 3 + (i % 3)],
      )
      for (const digits of [row, column, box]) expect(digits.sort().join('')).toBe('123456789')
    }
  }
})
