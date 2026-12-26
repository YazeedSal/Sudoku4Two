/**
 * The time by the server's clock. A device's own clock can be minutes off, so every reply
 * that says `server_time` corrects ours.
 */

/** A better reply (a quicker one) replaces the estimate; an old one is replaced anyway. */
const STALE_MS = 60_000

let offset = 0
let best: { roundTrip: number; at: number } | null = null

export function observe(serverTime: string, sentAt: number, receivedAt = Date.now()) {
  const server = Date.parse(serverTime)
  if (Number.isNaN(server)) return
  const roundTrip = Math.max(0, receivedAt - sentAt)
  // The server read its clock somewhere between the two: assume in the middle.
  const next = server - (sentAt + receivedAt) / 2
  const better =
    !best ||
    roundTrip <= best.roundTrip * 1.5 + 50 ||
    receivedAt - best.at > STALE_MS ||
    // Our clock was changed: the old estimate is worthless.
    Math.abs(next - offset) > roundTrip + best.roundTrip + 1000
  if (!better) return
  offset = next
  best = { roundTrip, at: receivedAt }
}

export const serverNow = () => Date.now() + offset

export function resetClock() {
  offset = 0
  best = null
}

/** Runs a call whose answer carries the server's time, and learns from it. */
export async function timed<T>(call: () => Promise<T>, time: (answer: T) => string | undefined) {
  const sentAt = Date.now()
  const answer = await call()
  const said = time(answer)
  if (said) observe(said, sentAt)
  return answer
}
