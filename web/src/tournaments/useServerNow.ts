import { useEffect, useState } from 'react'
import { serverNow } from './serverClock'

/** The server's time, read again every `every` milliseconds. Null stops it. */
export function useServerNow(every: number | null = 500): number {
  const [, setTick] = useState(0)
  useEffect(() => {
    if (every === null) return
    const timer = setInterval(() => setTick((n) => n + 1), every)
    return () => clearInterval(timer)
  }, [every])
  return serverNow()
}
