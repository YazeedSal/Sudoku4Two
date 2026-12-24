import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import App from './App'

test('shows the practice board', () => {
  render(<App />)
  expect(screen.getByRole('heading', { level: 1, name: /Sudoku/ })).toBeInTheDocument()
  expect(screen.getByRole('grid', { name: 'Sudoku board' })).toBeInTheDocument()
})
