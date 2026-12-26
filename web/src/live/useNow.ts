import { useEffect, useState } from 'react'

/** The time, kept current while `running`. */
export function useNow(running: boolean, every = 200): number {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!running) return
    const update = () => setNow(Date.now())
    // The time held may be from long ago.
    const first = setTimeout(update, 0)
    const tick = setInterval(update, every)
    return () => {
      clearTimeout(first)
      clearInterval(tick)
    }
  }, [running, every])
  return now
}
