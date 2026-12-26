/** The fixed reactions, their drawings, and whether this browser shows any at all. */
import { useSyncExternalStore } from 'react'
import { columnOf, rowOf } from '../board/cells'
import type { CellIndex } from '../contract/rest'
import type { React } from '../contract/live'

export type ReactionId = React['reaction']

export const REACTION_NAMES: Record<ReactionId, string> = {
  well_played: 'Well played',
  good_luck: 'Good luck',
  wow: 'Wow',
  oops: 'Oops',
  thanks: 'Thank you',
  hurry_up: 'Hurry up',
  heart: 'Love it',
  laugh: 'Haha',
  look_here: 'Look here',
}

const FACE = 'M12 3a9 9 0 100 18 9 9 0 000-18z'
const EYES = 'M9 9.5v.5 M15 9.5v.5'

/** Line drawings on a 24 by 24 grid, the same on every system (no emoji). */
export const REACTION_PATHS: Record<ReactionId, string> = {
  well_played:
    'M7 11v9H4v-9z M7 11l4-8c1.5 0 2.5 1 2.5 2.5L13 9h6a2 2 0 012 2.3l-1.3 7A2 2 0 0117.700 20H7',
  good_luck:
    'M12 11C7 11 2 9 4.500 5.500S11 4 12 11c1-7 5-9 7.500-5.500S17 11 12 11z M12 11c-5 0-10 2-7.500 5.500S11 18 12 11c1 7 5 9 7.500 5.500S17 11 12 11z M12 12q0 7 4 10',
  wow: `${FACE} ${EYES} M12 13.5a2 2.500 0 100 5 2 2.500 0 000-5z`,
  oops: `${FACE} ${EYES} M7.500 16.500l2-2 2 2 2-2 2 2`,
  thanks: `${FACE} M7.500 10q1.500-2 3 0 M13.500 10q1.500-2 3 0 M8 14.500q4 4 8 0`,
  hurry_up: 'M12 6a8 8 0 100 16 8 8 0 000-16z M12 10v4l3 2 M9 2h6 M12 2v4',
  heart: 'M12 20S3 14.500 3 8.800C3 6 5 4 7.700 4c1.800 0 3.400 1 4.300 2.600C12.900 5 14.500 4 16.300 4 19 4 21 6 21 8.800 21 14.500 12 20 12 20z',
  laugh: `${FACE} M7 9l3 1.500L7 12 M17 9l-3 1.500 3 1.500 M7.500 14h9q-1 4.500-4.500 4.500T7.500 14z`,
  look_here: 'M12 5a7 7 0 100 14 7 7 0 000-14z M12 2v6 M12 16v6 M2 12h6 M16 12h6',
}

export const BUBBLE_PATH = 'M4 4h16v12H10l-5 4v-4H4z M8 10h.01 M12 10h.01 M16 10h.01'

export function reactionText(reaction: ReactionId, cell: CellIndex | null): string {
  if (reaction !== 'look_here' || cell === null) return REACTION_NAMES[reaction]
  return `Look at row ${rowOf(cell) + 1}, column ${columnOf(cell) + 1}`
}

const KEY = 'sudoku4two.reactions'
const listeners = new Set<() => void>()
// Without storage it lasts until the page is closed.
let memory = true

export function reactionsOn(): boolean {
  try {
    return localStorage.getItem(KEY) !== 'off'
  } catch {
    return memory
  }
}

export function setReactionsOn(on: boolean) {
  memory = on
  try {
    localStorage.setItem(KEY, on ? 'on' : 'off')
  } catch {
    // Kept in memory.
  }
  listeners.forEach((listener) => listener())
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export const useReactionsOn = () => useSyncExternalStore(subscribe, reactionsOn)

const mutedKey = (gameId: string) => `sudoku4two.muted.${gameId}`

/** Muting is for one game, and lasts as long as the tab. */
export function storedMuted(gameId: string): boolean {
  try {
    return sessionStorage.getItem(mutedKey(gameId)) === 'yes'
  } catch {
    return false
  }
}

export function storeMuted(gameId: string, muted: boolean) {
  try {
    if (muted) sessionStorage.setItem(mutedKey(gameId), 'yes')
    else sessionStorage.removeItem(mutedKey(gameId))
  } catch {
    // The game remembers it.
  }
}
