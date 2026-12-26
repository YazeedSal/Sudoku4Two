import { expect, test } from 'vitest'
import { safePath } from './safePath'

test.each(['/', '/account', '/practice?x=1#y', '/a/%2F%2Fevil.example'])('keeps %s', (path) => {
  expect(safePath(path)).toBe(path)
})

test.each([
  null,
  '',
  'account',
  '//evil.example',
  '///evil.example',
  '/\\evil.example',
  '\\\\evil.example',
  'https://evil.example',
  'https:evil.example',
  'javascript:alert(1)',
  ' //evil.example',
  '/\t/evil.example',
  '/\n/evil.example',
  '/..//evil.example',
  '/.//evil.example',
  '/%2e%2e//evil.example',
  '/sign-in',
  '/sign-up/?next=%2F',
  '/reset-password#token=abc',
])('refuses %j', (path) => {
  expect(safePath(path)).toBeNull()
})
