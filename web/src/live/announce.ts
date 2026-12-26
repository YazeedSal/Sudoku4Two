/** What a screen reader is told: the important events, once each. */
import type { Snapshot } from './game'
import { otherName } from './names'

export function announcement(snapshot: Snapshot): string {
  const { event, info, status } = snapshot
  if (!event || !info) return ''
  const name = otherName(snapshot)
  const racing = info.mode === 'race' && status === 'active'
  switch (event.kind) {
    case 'partner-joined':
      return `${name} joined.`
    case 'partner-left':
      return racing
        ? `${name} disconnected, and loses after 2 minutes away.`
        : `${name} disconnected.`
    case 'partner-back':
      return `${name} is back.`
    case 'partner-quit':
      return info.mode === 'coop' && status === 'active'
        ? `${name} left. You can finish alone.`
        : `${name} left.`
    case 'countdown':
      return 'Get ready. The game starts in a few seconds.'
    case 'countdown-cancelled':
      return 'The countdown was stopped.'
    case 'started':
      return 'Go! The game has started.'
    case 'frozen':
      return 'Wrong digit. You are frozen for 10 seconds.'
    case 'unfrozen':
      return 'You can play again.'
    // Read where they show: the result takes the focus, and its offer is a status.
    case 'finished':
    case 'rematch-offered':
      return ''
    case 'partner-faster':
      return `${name} filled that cell first.`
    case 'nothing-to-undo':
      return `${name} changed those cells since, so they were left as they are.`
    case 'no-puzzles':
      return 'There are no puzzles for this room right now. Please try again later.'
  }
}

/** The events also shown on screen, for a few seconds. The others show by themselves. */
export const isNotice = (kind: string) =>
  kind === 'partner-faster' || kind === 'nothing-to-undo' || kind === 'no-puzzles'
