/**
 * Sends the finished offline games to the server, one at a time. Sending one again is
 * harmless: the server counts it once. A result leaves the device only when the server has
 * it, or when the player discards it.
 */
import { api, ApiError } from '../api/client'
import type { Id } from '../contract/rest'
import { listResults, markRefused, markSent } from './store'

/** Answers that say this result will never be taken. Anything else is worth another try. */
const FINAL = new Set(['not_found', 'wrong_grid', 'validation_error', 'move_id_reused'])

/** By player: the server asked for no more before this time. */
const heldUntil = new Map<Id, number>()
let sending: Promise<void> = Promise.resolve()

export const waitingUntil = (userId: Id) => {
  const until = heldUntil.get(userId)
  return until !== undefined && until > Date.now() ? until : null
}

async function send(userId: Id) {
  if (waitingUntil(userId) !== null) return
  for (const result of await listResults()) {
    if (result.userId !== userId || result.refused !== null) continue
    try {
      const answer = await api('submitOfflineResult', {
        body: {
          ticket: result.ticket,
          result_id: result.resultId,
          grid: result.grid,
        },
      })
      await markSent(result, answer.xp)
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      if (FINAL.has(error.code)) {
        await markRefused(result.resultId, error.code)
        continue
      }
      if (error.retryAfter !== null) heldUntil.set(userId, Date.now() + error.retryAfter * 1000)
      return
    }
  }
}

/** Sends what waits for this player, who must be the one signed in. */
export function sendResults(userId: Id): Promise<void> {
  // One after another: a call made while sending also sees what was added since.
  sending = sending.then(() => send(userId)).catch(() => {})
  return sending
}

export const resetOutbox = () => heldUntil.clear()
