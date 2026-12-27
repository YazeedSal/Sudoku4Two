import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ErrorBoundary } from './layout/ErrorBoundary'
import { fail, SIGNED_OUT, stubServer, visit } from './test-server'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  vi.restoreAllMocks()
})

const meta = (name: string) =>
  document.head.querySelector(`meta[name="${name}"]`)?.getAttribute('content') ?? null
const canonical = () =>
  document.head.querySelector('link[rel="canonical"]')?.getAttribute('href') ?? null

test.each(['/', '/levels/hard/', '/privacy', '/terms'])('%s may be listed', (path) => {
  vi.stubEnv('VITE_SITE_URL', 'https://sudoku.test/')
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit(path)
  expect(meta('robots')).toBeNull()
  expect(meta('description')).toBeTruthy()
  expect(canonical()).toBe(`https://sudoku.test${path.replace(/(.)\/$/, '$1')}`)
})

test.each(['/join/ABC234', '/friends/add/ABCDE23456', '/reset-password', '/account', '/live/x'])(
  '%s asks not to be listed',
  (path) => {
    vi.stubEnv('VITE_SITE_URL', 'https://sudoku.test')
    stubServer({ 'GET /api/auth/me': SIGNED_OUT })
    visit(path)
    expect(meta('robots')).toBe('noindex')
    expect(canonical()).toBeNull()
  },
)

test('ordinary pages end with the privacy and terms links, game pages do not', async () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/')
  const footer = within(screen.getByRole('contentinfo'))
  await userEvent.click(footer.getByRole('link', { name: 'Privacy' }))
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Privacy')
  await userEvent.click(screen.getAllByRole('link', { name: 'Terms' })[0])
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Terms')
})

test('a game page has no footer', () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/practice')
  expect(screen.queryByRole('contentinfo')).not.toBeInTheDocument()
})

test.each(['/privacy', '/terms'])('%s gives the contact address only if there is one', (path) => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  vi.stubEnv('VITE_CONTACT_EMAIL', '')
  const { unmount } = visit(path)
  expect(screen.queryByText(/Questions and requests/)).not.toBeInTheDocument()
  unmount()
  vi.stubEnv('VITE_CONTACT_EMAIL', 'help@sudoku.test')
  visit(path)
  expect(screen.getByRole('link', { name: 'help@sudoku.test' })).toHaveAttribute(
    'href',
    'mailto:help@sudoku.test',
  )
})

test('forgot password says when the site cannot send email', async () => {
  stubServer({
    'GET /api/auth/me': SIGNED_OUT,
    'POST /api/auth/password-reset': fail(503, 'email_unavailable'),
  })
  visit('/forgot-password')
  await userEvent.type(screen.getByLabelText('Email'), 'a@b.co')
  await userEvent.click(screen.getByRole('button', { name: 'Send the link' }))
  expect(await screen.findByText(/cannot send emails/)).toBeInTheDocument()
  expect(screen.queryByLabelText('Email')).not.toBeInTheDocument()
})

test('a crash shows a message and a way to reload', () => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
  function Broken(): never {
    throw new Error('broken')
  }
  render(
    <ErrorBoundary>
      <Broken />
    </ErrorBoundary>,
  )
  expect(screen.getByRole('heading')).toHaveTextContent('Something went wrong')
  expect(screen.getByRole('button', { name: 'Reload' })).toBeInTheDocument()
})
