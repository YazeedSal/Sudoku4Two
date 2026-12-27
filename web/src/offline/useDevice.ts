import { useEffect, useState } from 'react'
import type { Id } from '../contract/rest'
import { listLevels, listResults, subscribeStore, type SavedLevel, type WaitingResult } from './store'

export interface Device {
  /** This player's downloaded levels. */
  levels: SavedLevel[]
  /** Every result waiting on the device, whoever it belongs to. */
  results: WaitingResult[]
}

/** What is stored, kept up to date. Null until it has been read. */
export function useDevice(userId: Id | null): Device | null {
  const [state, setState] = useState<(Device & { userId: Id | null }) | null>(null)

  useEffect(() => {
    let current = true
    let asked = 0
    function read() {
      const mine = ++asked
      const levels = userId ? listLevels(userId) : Promise.resolve([])
      Promise.all([levels, listResults()]).then(
        ([levels, results]) => {
          if (current && mine === asked) setState({ userId, levels, results })
        },
        () => {
          if (current) setState({ userId, levels: [], results: [] })
        },
      )
    }
    read()
    const stop = subscribeStore(read)
    // Another tab may have changed it.
    document.addEventListener('visibilitychange', read)
    return () => {
      current = false
      stop()
      document.removeEventListener('visibilitychange', read)
    }
  }, [userId])

  return state && state.userId === userId ? state : null
}
