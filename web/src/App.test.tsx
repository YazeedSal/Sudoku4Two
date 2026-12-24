import { render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import App from './App'

afterEach(() => vi.unstubAllGlobals())

test('shows connected when the server is healthy', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}', { status: 200 })))
  render(<App />)
  expect(await screen.findByText('Server: connected')).toBeInTheDocument()
})

test('shows offline when the server cannot be reached', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed')))
  render(<App />)
  expect(await screen.findByText('Server: offline')).toBeInTheDocument()
})
