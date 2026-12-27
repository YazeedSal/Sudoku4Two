import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

afterEach(() => {
  cleanup()
  // Who played last is remembered there, and one test's player is not the next one's.
  if (typeof localStorage !== 'undefined') localStorage.clear()
})
