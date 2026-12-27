import { configure } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// A busy computer can take longer than the usual second to draw a page.
configure({ asyncUtilTimeout: 4_000 })

afterEach(cleanup)
