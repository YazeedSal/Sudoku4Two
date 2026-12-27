/**
 * What offline play keeps on the device, in IndexedDB: the downloaded levels with the game
 * being played on each, and the finished games the server does not have yet. Everything
 * belongs to one player, by user id, and is only ever shown to or sent for that player.
 */
import type { Difficulty, Id, OfflineLevel, XpGain } from '../contract/rest'

export interface Attempt {
  id: string
  showMistakes: boolean
  /** Worked out on the device from the clues. */
  solution: string
  grid: string
  notes: number[]
  seq: number
  mistakes: number
  status: 'active' | 'finished' | 'failed'
  elapsedMs: number
  /** When time was last counted; null while paused or over. */
  clockAt: number | null
  startedAt: number
}

export interface Solved {
  resultId: string
  /** Null until the server has the result. */
  xp: XpGain | null
}

export interface SavedLevel {
  key: string
  userId: Id
  /** The server's word that it gave this level to this player; sent with a result. */
  ticket: Id
  levelId: Id
  difficulty: Difficulty
  number: number
  puzzle: string
  attempt: Attempt | null
  /** The last time it was solved on this device. */
  solved: Solved | null
}

/** Who a result belongs to, as far as it needs to be told apart later. */
export interface Owner {
  user_id: Id
  display_name: string
  is_guest: boolean
}

export interface WaitingResult {
  resultId: string
  userId: Id
  owner: Owner
  ticket: Id
  levelId: Id
  difficulty: Difficulty
  number: number
  grid: string
  solvedAt: number
  /** Why the server will not take it. Such a result stays until the player discards it. */
  refused: string | null
}

const NAME = 'sudoku4two-offline'
const LEVELS = 'levels'
const RESULTS = 'results'

const listeners = new Set<() => void>()
export function subscribeStore(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}
const changed = () => listeners.forEach((listener) => listener())

/** Whether this browser can keep anything at all. */
export const canStore = () => typeof indexedDB !== 'undefined'

const done = <T>(request: IDBRequest<T>) =>
  new Promise<T>((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })

let opening: Promise<IDBDatabase> | null = null

function open(): Promise<IDBDatabase> {
  opening ??= new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(NAME, 1)
    request.onupgradeneeded = () => {
      request.result.createObjectStore(LEVELS, { keyPath: 'key' })
      request.result.createObjectStore(RESULTS, { keyPath: 'resultId' })
    }
    request.onsuccess = () => {
      // A later version of the site in another tab may need to change the database.
      request.result.onversionchange = () => {
        request.result.close()
        opening = null
      }
      resolve(request.result)
    }
    request.onerror = () => reject(request.error)
  }).catch((error: unknown) => {
    opening = null
    throw error
  })
  return opening
}

/**
 * One transaction over both stores: all of it is kept, or nothing. `work` must await
 * nothing but the database, or the transaction ends under it.
 */
async function transaction<T>(
  mode: IDBTransactionMode,
  work: (levels: IDBObjectStore, results: IDBObjectStore) => Promise<T>,
): Promise<T> {
  const tx = (await open()).transaction([LEVELS, RESULTS], mode)
  const committed = new Promise<void>((resolve, reject) => {
    tx.oncomplete = () => resolve()
    tx.onabort = tx.onerror = () => reject(tx.error)
  })
  committed.catch(() => {})
  let value: T
  try {
    value = await work(tx.objectStore(LEVELS), tx.objectStore(RESULTS))
  } catch (error) {
    try {
      tx.abort()
    } catch {
      // Ended already.
    }
    throw error
  }
  await committed
  if (mode === 'readwrite') changed()
  return value
}

const key = (userId: Id, levelId: Id) => `${userId}/${levelId}`

const order = ['easy', 'medium', 'hard', 'expert']

export async function listLevels(userId: Id): Promise<SavedLevel[]> {
  if (!canStore()) return []
  const all = await transaction('readonly', (levels) =>
    done<SavedLevel[]>(levels.getAll() as IDBRequest<SavedLevel[]>),
  )
  return all
    .filter((level) => level.userId === userId)
    .sort((a, b) => order.indexOf(a.difficulty) - order.indexOf(b.difficulty) || a.number - b.number)
}

export async function getLevel(userId: Id, levelId: Id): Promise<SavedLevel | null> {
  if (!canStore()) return null
  return transaction('readonly', async (levels) => {
    return ((await done(levels.get(key(userId, levelId)))) as SavedLevel) ?? null
  })
}

/** Keeps newly downloaded levels. One that is here already keeps its game. */
export async function addLevels(userId: Id, downloaded: OfflineLevel[]): Promise<void> {
  await transaction('readwrite', async (levels) => {
    for (const level of downloaded) {
      const id = key(userId, level.level_id)
      if (await done(levels.get(id))) continue
      const saved: SavedLevel = {
        key: id,
        userId,
        ticket: level.ticket,
        levelId: level.level_id,
        difficulty: level.difficulty,
        number: level.number,
        puzzle: level.puzzle,
        attempt: null,
        solved: null,
      }
      await done(levels.put(saved))
    }
  })
}

/** Removes levels from the device. Their waiting results are still sent. */
export async function removeLevels(userId: Id, levelIds: Id[]): Promise<void> {
  await transaction('readwrite', async (levels) => {
    for (const levelId of levelIds) await done(levels.delete(key(userId, levelId)))
  })
}

/**
 * Reads a level, lets `change` alter it, and keeps it together with the result it may
 * return. Null if the level is not on the device.
 */
export async function updateLevel(
  userId: Id,
  levelId: Id,
  change: (level: SavedLevel) => WaitingResult | void,
): Promise<SavedLevel | null> {
  return transaction('readwrite', async (levels, results) => {
    const level = (await done(levels.get(key(userId, levelId)))) as SavedLevel | undefined
    if (!level) return null
    const result = change(level)
    // The result first: a level never says solved without it.
    if (result) await done(results.put(result))
    await done(levels.put(level))
    return level
  })
}

/** Every waiting result on the device, oldest first, whoever it belongs to. */
export async function listResults(): Promise<WaitingResult[]> {
  if (!canStore()) return []
  const all = await transaction('readonly', (_, results) =>
    done<WaitingResult[]>(results.getAll() as IDBRequest<WaitingResult[]>),
  )
  return all.sort((a, b) => a.solvedAt - b.solvedAt)
}

/**
 * The server has it: its level learns what it earned, and the result goes. The removal is
 * last, so that if anything fails the result stays and is sent again.
 */
export async function markSent(result: WaitingResult, xp: XpGain): Promise<void> {
  await transaction('readwrite', async (levels, results) => {
    const level = (await done(levels.get(key(result.userId, result.levelId)))) as
      | SavedLevel
      | undefined
    if (level?.solved?.resultId === result.resultId) {
      level.solved.xp = xp
      await done(levels.put(level))
    }
    await done(results.delete(result.resultId))
  })
}

export async function markRefused(resultId: string, reason: string): Promise<void> {
  await transaction('readwrite', async (_, results) => {
    const result = (await done(results.get(resultId))) as WaitingResult | undefined
    if (result) await done(results.put({ ...result, refused: reason }))
  })
}

export async function discardResult(resultId: string): Promise<void> {
  await transaction('readwrite', async (_, results) => {
    await done(results.delete(resultId))
  })
}

/** Everything of a player who is deleted. */
export async function removePlayer(userId: Id): Promise<void> {
  if (!canStore()) return
  await transaction('readwrite', async (levels, results) => {
    for (const level of (await done(levels.getAll())) as SavedLevel[]) {
      if (level.userId === userId) await done(levels.delete(level.key))
    }
    for (const result of (await done(results.getAll())) as WaitingResult[]) {
      if (result.userId === userId) await done(results.delete(result.resultId))
    }
  })
}
