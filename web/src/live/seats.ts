/**
 * The live games this browser has been in. Connecting to a waiting room takes a seat, so a
 * page does that by itself only for a game listed here; and the last one still open is
 * offered again after a reload.
 */
import type { Id, RoomMode } from '../contract/rest'

const KEY = 'sudoku4two.liveGames'
const KEPT = 20

export interface Seat {
  userId: Id
  gameId: Id
  mode: RoomMode | null
  over: boolean
}

// Without storage it lasts until the page is closed.
let memory: Seat[] = []

function read(): Seat[] {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(stored) ? (stored as Seat[]) : []
  } catch {
    return memory
  }
}

function write(seats: Seat[]) {
  memory = seats
  try {
    localStorage.setItem(KEY, JSON.stringify(seats))
  } catch {
    // Kept in memory.
  }
}

const is = (userId: Id, gameId: Id) => (seat: Seat) =>
  seat.userId === userId && seat.gameId === gameId

export const knowsSeat = (userId: Id, gameId: Id) => read().some(is(userId, gameId))

/** Adds the game, or brings what is known of it up to date. */
export function rememberSeat(userId: Id, gameId: Id, values: Partial<Seat> = {}) {
  const seats = read()
  const old = seats.find(is(userId, gameId))
  const next = { mode: null, over: false, ...old, ...values, userId, gameId }
  if (old && old.mode === next.mode && old.over === next.over) return
  const rest = seats.filter((seat) => seat !== old)
  // A changed one keeps its place: the latest joined is the one offered.
  if (old) rest.splice(seats.indexOf(old), 0, next)
  else rest.push(next)
  write(rest.slice(-KEPT))
}

export function forgetSeat(userId: Id, gameId: Id) {
  const match = is(userId, gameId)
  write(read().filter((seat) => !match(seat)))
}

export const openSeat = (userId: Id): Seat | null =>
  read().findLast((seat) => seat.userId === userId && !seat.over) ?? null
