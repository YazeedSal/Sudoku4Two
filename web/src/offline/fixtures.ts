// For tests of offline play: downloaded levels, and an empty device.
import 'fake-indexeddb/auto'
import type { OfflineLevel } from '../contract/rest'
import { SAMPLES } from '../practice/samples'
import { resetOutbox } from './outbox'
import { listLevels, listResults, removePlayer } from './store'

export const [{ puzzle, solution }] = SAMPLES
export const empties = [...puzzle].flatMap((digit, cell) => (digit === '0' ? [cell] : []))

export const offlineLevel = (number: number): OfflineLevel => ({
  ticket: `ticket-${number}`,
  level_id: `L${number}`,
  difficulty: 'easy',
  number,
  puzzle,
})

export async function emptyDevice(...users: string[]) {
  for (const user of users) await removePlayer(user)
  for (const result of await listResults()) await removePlayer(result.userId)
  resetOutbox()
  if ((await listLevels(users[0] ?? 'u1')).length) throw new Error('Not empty')
}
