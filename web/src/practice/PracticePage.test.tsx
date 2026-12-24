import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { PracticePage } from './PracticePage'
import { SAMPLES } from './samples'

const [{ puzzle, solution }] = SAMPLES
const empty = [...puzzle].flatMap((digit, cell) => (digit === '0' ? [cell] : []))
const given = puzzle.search(/[1-9]/)
const wrongFor = (cell: number) => (Number(solution[cell]) % 9) + 1

const cells = () => screen.getAllByRole('gridcell')
const cellName = (cell: number) => cells()[cell].getAttribute('aria-label')!
const at = (cell: number) => `Row ${Math.floor(cell / 9) + 1}, column ${(cell % 9) + 1}`
const press = (key: string, options: object = {}) =>
  fireEvent.keyDown(document.activeElement ?? document.body, { key, ...options })
const enter = (cell: number, digit: number | string) => {
  fireEvent.click(cells()[cell])
  press(String(digit))
}
const status = () => screen.getByRole('status')
const showMistakes = () => screen.getByRole('checkbox', { name: 'Show mistakes' })
const restart = () => fireEvent.click(screen.getByRole('button', { name: 'Restart level' }))

beforeEach(() => {
  localStorage.clear()
  vi.restoreAllMocks()
})

test('cells say where they are and what they hold', () => {
  render(<PracticePage />)
  expect(cellName(given)).toBe(`${at(given)}, ${puzzle[given]}, given`)
  const cell = empty[0]
  expect(cellName(cell)).toBe(`${at(cell)}, empty`)

  fireEvent.click(cells()[cell])
  press('n')
  press('4')
  press('1')
  expect(cellName(cell)).toBe(`${at(cell)}, empty, notes 1 4`)
})

describe('keyboard', () => {
  test('one tab stop, and arrows move the selection and the focus', async () => {
    render(<PracticePage />)
    expect(cells().filter((cell) => cell.tabIndex === 0)).toHaveLength(1)

    fireEvent.click(cells()[0])
    press('ArrowRight')
    press('ArrowDown')
    expect(cells()[10]).toHaveFocus()
    expect(cells()[10]).toHaveAttribute('aria-selected', 'true')
    expect(cells().filter((cell) => cell.tabIndex === 0)).toEqual([cells()[10]])

    press('ArrowUp')
    press('ArrowUp')
    expect(cells()[1]).toHaveFocus()

    await userEvent.tab()
    expect(cells()).not.toContain(document.activeElement)
  })

  test.each(['0', 'Backspace', 'Delete'])('%s erases', (key) => {
    render(<PracticePage />)
    enter(empty[0], solution[empty[0]])
    press(key)
    expect(cellName(empty[0])).toBe(`${at(empty[0])}, empty`)
  })

  test('undo and redo', () => {
    render(<PracticePage />)
    const cell = empty[0]
    const filled = `${at(cell)}, ${solution[cell]}`
    enter(cell, solution[cell])

    press('z', { ctrlKey: true })
    expect(cellName(cell)).toBe(`${at(cell)}, empty`)
    press('Z', { ctrlKey: true, shiftKey: true })
    expect(cellName(cell)).toBe(filled)
    press('z', { metaKey: true })
    press('y', { ctrlKey: true })
    expect(cellName(cell)).toBe(filled)
  })

  test('other browser shortcuts are left alone', () => {
    render(<PracticePage />)
    fireEvent.click(cells()[empty[0]])
    for (const [key, modifier] of [['1', 'ctrlKey'], ['n', 'metaKey'], ['ArrowLeft', 'altKey']]) {
      expect(press(key, { [modifier]: true })).toBe(true) // not prevented
    }
    expect(cellName(empty[0])).toBe(`${at(empty[0])}, empty`)
  })

  test('givens cannot be changed', () => {
    render(<PracticePage />)
    enter(given, wrongFor(given))
    press('Delete')
    expect(cellName(given)).toBe(`${at(given)}, ${puzzle[given]}, given`)
  })
})

describe('mistakes shown', () => {
  test('a wrong digit is marked, counted and announced; undo keeps the count', () => {
    render(<PracticePage />)
    const cell = empty[0]
    enter(cell, wrongFor(cell))
    expect(cellName(cell)).toBe(`${at(cell)}, ${wrongFor(cell)}, wrong`)
    expect(status()).toHaveTextContent('Wrong digit. Mistake 1 of 3.')

    press('z', { ctrlKey: true })
    expect(cellName(cell)).toBe(`${at(cell)}, empty`)
    expect(screen.getByText(/^Mistakes/)).toHaveTextContent('Mistakes 1 of 3')
  })

  test('the third ends the attempt until the level is restarted', () => {
    render(<PracticePage />)
    empty.slice(0, 3).forEach((cell) => enter(cell, wrongFor(cell)))
    expect(status()).toHaveTextContent('This attempt is over')
    expect(screen.getByRole('button', { name: 'Undo' })).toBeDisabled()
    expect(screen.getByRole('button', { name: /^Enter 1,/ })).toBeDisabled()

    enter(empty[3], solution[empty[3]])
    press('z', { ctrlKey: true })
    expect(cellName(empty[3])).toBe(`${at(empty[3])}, empty`)
    expect(cellName(empty[2])).toContain('wrong')

    restart()
    expect(cells()[0]).toHaveFocus()
    expect(cellName(empty[0])).toBe(`${at(empty[0])}, empty`)
    expect(screen.getByText(/^Mistakes/)).toHaveTextContent('Mistakes 0 of 3')
    expect(status()).toBeEmptyDOMElement()
  })
})

describe('mistakes hidden', () => {
  beforeEach(() => localStorage.setItem('sudoku4two.showMistakes', 'false'))

  test('nothing hints at wrong digits and there is no limit', () => {
    render(<PracticePage />)
    empty.slice(0, 4).forEach((cell) => enter(cell, wrongFor(cell)))
    expect(cells().some((cell) => cell.getAttribute('aria-label')!.includes('wrong'))).toBe(false)
    expect(status()).toBeEmptyDOMElement()
    expect(screen.getByText('Mistakes are hidden')).toBeInTheDocument()
    enter(empty[4], solution[empty[4]])
    expect(cellName(empty[4])).toContain(solution[empty[4]])
  })

  test('a full but wrong grid says so without saying where', () => {
    render(<PracticePage />)
    const [first, ...rest] = empty
    enter(first, wrongFor(first))
    rest.forEach((cell) => enter(cell, solution[cell]))
    expect(status()).toHaveTextContent('The grid is full, but something is not right.')
    expect(cells().some((cell) => cell.getAttribute('aria-label')!.includes('wrong'))).toBe(false)

    enter(first, solution[first])
    expect(status()).toHaveTextContent('Solved!')
  })
})

test('solving the puzzle shows a finish message', () => {
  render(<PracticePage />)
  empty.forEach((cell) => enter(cell, solution[cell]))
  expect(status()).toHaveTextContent('Solved!')
  expect(screen.getByRole('button', { name: 'Restart level' })).toBeInTheDocument()
})

test('changing the setting applies from the next restart, and says so', () => {
  render(<PracticePage />)
  fireEvent.click(showMistakes())
  expect(screen.getByText(/still has mistakes shown/)).toBeInTheDocument()
  enter(empty[0], wrongFor(empty[0]))
  expect(cellName(empty[0])).toContain('wrong')

  restart()
  enter(empty[0], wrongFor(empty[0]))
  expect(cellName(empty[0])).not.toContain('wrong')
  expect(localStorage.getItem('sudoku4two.showMistakes')).toBe('false')
})

test('works when storage is unavailable', () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new DOMException('denied')
  })
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new DOMException('denied')
  })
  render(<PracticePage />)
  expect(showMistakes()).toBeChecked()
  fireEvent.click(showMistakes())
  expect(showMistakes()).not.toBeChecked()
})

test('the pad shows what is left and enters digits, as notes when asked', () => {
  render(<PracticePage />)
  const cell = empty[0]
  const digit = Number(solution[cell])
  const left = [...puzzle].filter((d) => d === String(digit)).length
  fireEvent.click(cells()[cell])

  fireEvent.click(screen.getByRole('button', { name: 'Notes' }))
  fireEvent.click(screen.getByRole('button', { name: `Note ${digit}, ${9 - left} left` }))
  expect(cellName(cell)).toContain(`notes ${digit}`)

  fireEvent.click(screen.getByRole('button', { name: 'Notes' }))
  fireEvent.click(screen.getByRole('button', { name: `Enter ${digit}, ${9 - left} left` }))
  expect(cellName(cell)).toBe(`${at(cell)}, ${digit}`)
  expect(screen.getByRole('button', { name: `Enter ${digit}, ${8 - left} left` })).toBeEnabled()
})

test('each sample starts fresh', () => {
  render(<PracticePage />)
  enter(empty[0], solution[empty[0]])
  fireEvent.click(screen.getByRole('button', { name: 'Puzzle 2' }))
  const second = SAMPLES[1].puzzle
  expect(cells().map((cell) => cell.textContent || '0').join('')).toBe(second)
})
