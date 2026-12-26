// A stand-in for the live connection of one game. Tests play the server's side.
import { puzzle, solution } from './test-game'
import type {
  ClientMessage,
  Joined,
  MoveAccepted,
  PlayerInfo,
  ServerMessage,
  State,
} from './contract/live'
import type { BoardState, RoomMode } from './contract/rest'

export class FakeSocket {
  static all: FakeSocket[] = []
  onopen: ((event: unknown) => void) | null = null
  onmessage: ((event: { data: unknown }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  sent: ClientMessage[] = []
  closed = false
  url: string

  constructor(url = '') {
    this.url = url
    FakeSocket.all.push(this)
  }
  send(data: string) {
    this.sent.push(JSON.parse(data) as ClientMessage)
  }
  close() {
    this.closed = true
  }

  open() {
    this.onopen?.({})
  }
  say(...messages: ServerMessage[]) {
    for (const message of messages) this.onmessage?.({ data: JSON.stringify(message) })
  }
  drop(code = 1006) {
    this.onclose?.({ code })
  }
  of<T extends ClientMessage['type']>(type: T) {
    return this.sent.filter((m): m is Extract<ClientMessage, { type: T }> => m.type === type)
  }
}

export const socket = () => FakeSocket.all.at(-1)!

export const player = (id: string, name: string, extra: Partial<PlayerInfo> = {}): PlayerInfo => ({
  player_id: id,
  display_name: name,
  connected: true,
  ready: false,
  ...extra,
})

export const BOTH = [player('p1', 'Ann'), player('p2', 'Bob')]

export const joined = (mode: RoomMode, extra: Partial<Joined> = {}): Joined => ({
  type: 'joined',
  game_id: 'g1',
  join_code: 'ABC234',
  mode,
  difficulty: 'easy',
  you: 'p1',
  players: BOTH,
  quick: false,
  ...extra,
})

export const blankBoard = (): BoardState => ({
  puzzle,
  grid: puzzle,
  notes: Array<number>(81).fill(0),
  wrong_cells: [],
})

/** A running game; pass `status: 'waiting', board: null` for a room. */
export const state = (mode: RoomMode, extra: Partial<State> = {}): State => ({
  type: 'state',
  seq: 0,
  status: 'active',
  players: BOTH,
  board: blankBoard(),
  mistakes: 0,
  opponents: mode === 'race' ? [{ player_id: 'p2', filled_cells: 0, mistakes: 0 }] : [],
  starts_at: new Date(Date.now()).toISOString(),
  server_time: new Date(Date.now()).toISOString(),
  elapsed_ms: 0,
  results: null,
  xp: null,
  locked_until: null,
  entered_by: mode === 'coop' ? Array<string | null>(81).fill(null) : null,
  ready_by: null,
  ...extra,
})

export const waiting = (mode: RoomMode, extra: Partial<State> = {}) =>
  state(mode, { status: 'waiting', board: null, starts_at: null, opponents: [], ...extra })

export const accepted = (
  seq: number,
  cell: number,
  digit: number,
  filled: number,
  extra: Partial<MoveAccepted> = {},
): MoveAccepted => ({
  type: 'move_accepted',
  seq,
  move_id: `server-${seq}`,
  player_id: 'p2',
  changes: [{ cell, digit, notes: 0, wrong: digit !== 0 && digit !== Number(solution[cell]) }],
  mistakes: 0,
  filled_cells: filled,
  locked_until: null,
  ...extra,
})
