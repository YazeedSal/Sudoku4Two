/** Which game was open last, so that the home page can offer to continue it. */
import type { Difficulty } from '../contract/rest'

const KEY = 'sudoku4two.lastGame'

export interface LastGame {
  userId: string
  gameId: string
  difficulty: Difficulty
  number: number | null
}

export function lastGame(userId: string): LastGame | null {
  try {
    const stored = JSON.parse(localStorage.getItem(KEY) ?? 'null') as LastGame | null
    return stored?.userId === userId && typeof stored.gameId === 'string' ? stored : null
  } catch {
    return null
  }
}

export function rememberGame(game: LastGame) {
  try {
    localStorage.setItem(KEY, JSON.stringify(game))
  } catch {
    // Without storage the home page just does not offer it.
  }
}

export function forgetGame(gameId: string) {
  try {
    const stored = JSON.parse(localStorage.getItem(KEY) ?? 'null') as LastGame | null
    if (stored?.gameId === gameId) localStorage.removeItem(KEY)
  } catch {
    // Nothing to forget.
  }
}
