import { useEffect, useState } from 'react'
import { formatTime } from './format'
import { timeOn, type Timer } from './sync'

export function GameClock({ timer }: { timer: Timer }) {
  const [now, setNow] = useState(Date.now)

  useEffect(() => {
    // Until the first tick `now` may be older than the timer, which then shows its own time.
    if (!timer.running) return
    const tick = setInterval(() => setNow(Date.now()), 250)
    return () => clearInterval(tick)
  }, [timer])

  return (
    <span className="clock" role="timer" aria-label="Time">
      {formatTime(timeOn(timer, now))}
    </span>
  )
}
