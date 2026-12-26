import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ACCOUNT, ok, SIGNED_OUT, stubServer, visit } from '../test-server'
import { invite, overview, player } from '../test-social'
import { NAVIGATION } from './navigation'

beforeEach(() => sessionStorage.clear())
afterEach(() => vi.unstubAllGlobals())

const nav = () => within(screen.getByRole('navigation', { name: 'Main' }))
const menu = () => nav().getByRole('button', { name: /^Menu/ })

test('has every entry, for visitors too', () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/')
  for (const { to, label } of NAVIGATION) {
    expect(nav().getByRole('link', { name: label })).toHaveAttribute('href', to)
  }
})

test('the menu opens, closes with Escape, and closes after going somewhere', async () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/')
  expect(menu()).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(menu())
  expect(menu()).toHaveAttribute('aria-expanded', 'true')
  await userEvent.tab()
  expect(nav().getByRole('link', { name: NAVIGATION[0].label })).toHaveFocus()
  await userEvent.keyboard('{Escape}')
  expect(menu()).toHaveAttribute('aria-expanded', 'false')
  expect(menu()).toHaveFocus()

  await userEvent.click(menu())
  await userEvent.click(nav().getByRole('link', { name: 'Leaderboard' }))
  expect(window.location.pathname).toBe('/leaderboard')
  expect(menu()).toHaveAttribute('aria-expanded', 'false')
  expect(screen.getByRole('heading', { level: 1 })).toHaveFocus()
})

test('the menu closes on a click elsewhere and when tabbing out of it', async () => {
  stubServer({ 'GET /api/auth/me': SIGNED_OUT })
  visit('/')
  await userEvent.click(menu())
  await userEvent.click(screen.getByRole('main'))
  expect(menu()).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(menu())
  for (let i = 0; i <= NAVIGATION.length; i++) await userEvent.tab()
  expect(menu()).toHaveAttribute('aria-expanded', 'false')
})

test('counts requests and invitations together', async () => {
  stubServer({
    'GET /api/auth/me': ok(ACCOUNT),
    'GET /api/social': ok(
      overview({
        incoming: [{ player: player('kim'), sent_at: '2026-12-26T10:00:00Z' }],
        invites: [invite('i1')],
      }),
    ),
  })
  visit('/')
  expect(await nav().findByRole('button', { name: 'Menu, 2 new' })).toBeInTheDocument()
  expect(nav().getByRole('link', { name: 'Friends, 2 new' })).toBeInTheDocument()
})
