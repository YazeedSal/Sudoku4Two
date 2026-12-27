import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach } from 'vitest'

// A busy computer can take longer than the usual second to draw a page.
configure({ asyncUtilTimeout: 4_000 })

afterEach(() => {
  cleanup()
  // Who played last is remembered there, and one test's player is not the next one's.
  if (typeof localStorage !== 'undefined') localStorage.clear()
})
