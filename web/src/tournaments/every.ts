import type { Standings, Tournament } from '../contract/rest'
import { serverNow } from './serverClock'

/** How often the page is asked for again, sooner when a start or end is near. */
export function tournamentEvery(t: Tournament | null): number | null {
  if (!t) return 10_000
  if (t.status === 'cancelled') return null
  const soon = (at: string, most: number) =>
    Math.min(most, Math.max(1_000, Date.parse(at) - serverNow() + 300))
  // A host can start a private one 10 seconds ahead, so look often while waiting for it.
  if (t.status === 'upcoming') return soon(t.starts_at, t.kind === 'private' ? 5_000 : 20_000)
  if (t.status === 'running') return soon(t.ends_at, 15_000)
  return t.results_final ? null : 5_000
}

export const standingsEvery = (s: Standings | null) =>
  s?.final ? null : s?.status === 'ended' ? 5_000 : 10_000
