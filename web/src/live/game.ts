/**
 * One race or co-op game as this player sees it: what the server has said, the moves not yet
 * answered, and what can be done. The connection itself is link.ts. No React here.
 *
 * Moves go one at a time, each after the answer to the one before, so that an unanswered one
 * can be sent again with its id and undo knows what came before it.
 */
import type { EnteredBy } from '../board/Board'
import { digitAt, isGiven } from '../board/cells'
import type { Targets } from '../board/moves'
import type {
  Difficulty,
  Joined,
  MatchClosed,
  MoveAccepted,
  MoveRejected,
  PlayerInfo,
  PlayerResult,
  ServerMessage,
  State,
  XpGain,
} from '../contract/live'
import type { BoardState, CellIndex, MoveAction, MoveId, RoomMode } from '../contract/rest'
import * as ledgers from '../game/ledger'
import { newMoveId } from '../game/line'
import { createLink, liveUrl, type LinkState, type Socket, type Stop } from './link'
import { reactionsOn, storedMuted, storeMuted, type ReactionId } from './reactions'

/** More unanswered moves than this are refused. */
export const MAX_PENDING = 100
/** Between two moves sent: well inside the server's 20 messages a second. */
export const MOVE_GAP_MS = 80
/** A move unanswered for this long: the connection is made again. */
export const ANSWER_MS = 10_000
/** Wait after `rate_limited` before the same move is tried again. */
export const RATE_WAIT_MS = 3_000
export const CURSOR_GAP_MS = 250
/** Between two reactions: the server takes 5 in 10 seconds. */
export const REACT_GAP_MS = 2_000
/** How long the other's reaction stays. */
export const REACTION_MS = 4_000
const CHANNEL = 'sudoku4two.live'

export type Status = State['status']

export interface Player extends PlayerInfo {
  /** Left on purpose, as far as this page has seen. */
  quit: boolean
}

export type EventKind =
  | 'partner-joined'
  | 'partner-left'
  | 'partner-back'
  | 'partner-quit'
  | 'countdown'
  | 'countdown-cancelled'
  | 'started'
  | 'frozen'
  | 'unfrozen'
  | 'finished'
  | 'rematch-offered'
  | 'partner-faster'
  | 'nothing-to-undo'
  | 'no-puzzles'

export interface Info {
  mode: RoomMode
  difficulty: Difficulty
  joinCode: string
  you: string
  /** A quick match with a stranger. */
  quick: boolean
}

export interface Received {
  id: number
  reaction: ReactionId
  cell: CellIndex | null
}

export interface Rematch {
  /** Asked here. */
  mine: boolean
  theirs: boolean
  ready: { gameId: string; joinCode: string } | null
  /** The other has left: there can be none. */
  gone: boolean
}

export interface Snapshot {
  link: LinkState
  stopped: Stop | null
  info: Info | null
  players: Player[]
  status: Status | null
  /** By the local clock. */
  startsAt: number | null
  board: BoardState | null
  enteredBy: ReadonlyArray<EnteredBy | null>
  mistakes: number
  opponent: { filled: number; mistakes: number } | null
  partnerCell: CellIndex | null
  pending: number
  /** By the local clock; null when moves are allowed. */
  lockedUntil: number | null
  results: PlayerResult[] | null
  /** What this player earned, once it is over. Null when nothing was. */
  xp: XpGain | null
  /** How long the game lasted, once it is over. */
  elapsedMs: number
  rematch: Rematch
  /** Quick match, before the start: ready by then, by the local clock. */
  readyBy: number | null
  /** Why a quick match did not start. */
  closed: MatchClosed['reason'] | null
  /** What the other has just sent, unless muted or switched off. */
  reaction: Received | null
  /** What this player has just sent. */
  sentReaction: ReactionId | null
  /** Too soon for another reaction. */
  reactWait: boolean
  muted: boolean
  /** The last thing that happened that is worth saying. */
  event: { id: number; kind: EventKind } | null
}

export interface Dependencies {
  open?: () => Socket
  newId?: () => MoveId
}

const noRematch: Rematch = { mine: false, theirs: false, ready: null, gone: false }
const isOver = (status: Status | null) => status === 'finished' || status === 'abandoned'

export function createLiveGame(
  gameId: string,
  { open = () => new WebSocket(liveUrl(gameId)) as Socket, newId = newMoveId }: Dependencies = {},
) {
  let info: Info | null = null
  let players: Player[] = []
  let status: Status | null = null
  let startsAt: number | null = null
  let ledger: ledgers.Ledger | null = null
  let authors: (string | null)[] = []
  let mistakes = 0
  let opponent: Snapshot['opponent'] = null
  let partnerCell: CellIndex | null = null
  let lockedUntil: number | null = null
  let results: PlayerResult[] | null = null
  let xp: XpGain | null = null
  let elapsedMs = 0
  let rematch = noRematch
  let readyBy: number | null = null
  let closed: Snapshot['closed'] = null
  let reaction: Received | null = null
  let reactionId = 0
  let reactionTimer: ReturnType<typeof setTimeout> | undefined
  let sentReaction: ReactionId | null = null
  let reactTimer: ReturnType<typeof setTimeout> | undefined
  let muted = storedMuted(gameId)
  let event: Snapshot['event'] = null

  let inflight: MoveId | null = null
  let sentAt = -Infinity
  let pumping: ReturnType<typeof setTimeout> | undefined
  let answer: ReturnType<typeof setTimeout> | undefined
  let thaw: ReturnType<typeof setTimeout> | undefined
  let cursorTimer: ReturnType<typeof setTimeout> | undefined
  let myCell: CellIndex | null = null
  let sentCell: CellIndex | null = null
  let cursorAt = -Infinity
  let openedAt = 0
  let disposed = false
  const listeners = new Set<() => void>()

  const link = createLink({
    open: () => {
      openedAt = Date.now()
      return open()
    },
    lastSeq: () => ledger?.seq ?? null,
    onMessage: receive,
    onChange: connectionChanged,
  })

  const channel =
    typeof BroadcastChannel === 'function' ? new BroadcastChannel(CHANNEL) : undefined
  if (channel) {
    // Another tab of this browser took the seat, perhaps while this one could not be told.
    channel.onmessage = ({ data }) => {
      const claim = data as { gameId: string; openedAt: number }
      if (claim.gameId === gameId && claim.openedAt > openedAt) link.stop('replaced')
    }
  }

  const serverNow = () => Date.now() + link.offset()
  const local = (time: number | null) => (time === null ? null : time - link.offset())
  const me = () => players.find((player) => player.player_id === info?.you)

  function boardView(): BoardState | null {
    return ledger && ledgers.view(ledger)
  }

  function authorsFor(board: BoardState | null): (EnteredBy | null)[] {
    if (!ledger || !board || info?.mode !== 'coop') return []
    const { confirmed } = ledger
    return authors.map((author, cell) => {
      if (digitAt(board.grid, cell) === 0 || isGiven(board, cell)) return null
      // A digit of ours not yet answered.
      if (board.grid[cell] !== confirmed.grid[cell]) return 'self'
      return author === null ? null : author === info!.you ? 'self' : 'partner'
    })
  }

  function makeSnapshot(): Snapshot {
    const board = boardView()
    return {
      link: link.state(),
      stopped: link.stopped(),
      info,
      players,
      status,
      startsAt: local(startsAt),
      board,
      enteredBy: authorsFor(board),
      mistakes,
      opponent,
      partnerCell,
      pending: ledger?.pending.length ?? 0,
      lockedUntil: local(lockedUntil),
      results,
      xp,
      elapsedMs,
      rematch,
      readyBy: local(readyBy),
      closed,
      reaction,
      sentReaction,
      reactWait: reactTimer !== undefined,
      muted,
      event,
    }
  }
  let snapshot = makeSnapshot()

  function changed() {
    if (disposed) return
    snapshot = makeSnapshot()
    listeners.forEach((listener) => listener())
  }

  function happened(kind: EventKind) {
    event = { id: (event?.id ?? 0) + 1, kind }
  }

  function stopSending() {
    inflight = null
    clearTimeout(pumping)
    clearTimeout(answer)
    pumping = answer = undefined
  }

  function connectionChanged() {
    if (link.state() !== 'open' || link.stopped()) {
      stopSending()
      clearTimeout(cursorTimer)
      cursorTimer = undefined
      partnerCell = null
    }
    // The clock was corrected: the freeze ends at another moment.
    else if (lockedUntil !== null) freeze(lockedUntil)
    changed()
  }

  /** Sends the oldest unanswered move, if none is under way. */
  function pump() {
    if (disposed || inflight || pumping !== undefined || !ledger) return
    if (link.state() !== 'open' || link.stopped() || status !== 'active') return
    ledger = ledgers.expand(ledger, newId)
    const head = ledger.pending[0] as ledgers.PendingMove | undefined
    if (!head) return
    const wait = sentAt + MOVE_GAP_MS - Date.now()
    if (wait > 0) return later(wait)
    inflight = head.id
    sentAt = Date.now()
    link.send({ type: 'move', move_id: head.id, action: head.action })
    answer = setTimeout(() => link.resync(), ANSWER_MS)
  }

  function later(ms: number) {
    pumping = setTimeout(() => {
      pumping = undefined
      pump()
      changed()
    }, ms)
  }

  /** Blocks moves until the server's time `until`. */
  function freeze(until: number | null) {
    clearTimeout(thaw)
    const left = until === null ? 0 : until - serverNow()
    if (left <= 0) {
      lockedUntil = null
      return
    }
    lockedUntil = until
    thaw = setTimeout(() => {
      lockedUntil = null
      happened('unfrozen')
      changed()
    }, left)
  }

  function setPlayer(id: string, values: Partial<Player>) {
    players = players.map((player) =>
      player.player_id === id ? { ...player, ...values } : player,
    )
  }

  function sendCursor() {
    if (cursorTimer !== undefined || info?.mode !== 'coop' || status !== 'active') return
    if (myCell === sentCell) return
    const wait = cursorAt + CURSOR_GAP_MS - Date.now()
    if (wait > 0) {
      cursorTimer = setTimeout(() => {
        cursorTimer = undefined
        sendCursor()
      }, wait)
      return
    }
    if (link.send({ type: 'cursor', cell: myCell })) {
      sentCell = myCell
      cursorAt = Date.now()
    }
  }

  function dropReaction() {
    clearTimeout(reactionTimer)
    reaction = null
  }

  function takeReaction(sent: ReactionId, cell: CellIndex | null) {
    if (muted || !reactionsOn()) return
    dropReaction()
    reaction = { id: ++reactionId, reaction: sent, cell }
    reactionTimer = setTimeout(() => {
      reaction = null
      changed()
    }, REACTION_MS)
  }

  /** No further reaction for this long. */
  function holdReactions(ms: number) {
    clearTimeout(reactTimer)
    reactTimer = setTimeout(() => {
      reactTimer = undefined
      sentReaction = null
      changed()
    }, ms)
  }

  function takeJoined(message: Joined) {
    info = {
      mode: message.mode,
      difficulty: message.difficulty,
      joinCode: message.join_code,
      you: message.you,
      quick: message.quick,
    }
    players = message.players.map((player) => ({ ...player, quit: false }))
  }

  function takeState(message: State) {
    const before = status
    stopSending()
    status = message.status
    players = message.players.map((player) => ({
      ...player,
      quit:
        !player.connected &&
        players.some((old) => old.player_id === player.player_id && old.quit),
    }))
    startsAt = message.starts_at === null ? null : Date.parse(message.starts_at)
    mistakes = message.mistakes
    const other = message.opponents[0]
    opponent = other ? { filled: other.filled_cells, mistakes: other.mistakes } : null
    results = message.results
    xp = message.xp
    elapsedMs = message.elapsed_ms
    readyBy = message.ready_by === null ? null : Date.parse(message.ready_by)

    const entered = message.entered_by
    const theirs = (entered ?? []).flatMap((author, cell) =>
      author !== null && author !== info?.you && authors[cell] !== author ? [cell] : [],
    )
    if (message.board === null) ledger = null
    else if (!ledger) ledger = ledgers.createLedger(message.board, message.seq)
    else if (info?.mode === 'coop') {
      ledger = ledgers.adoptShared(ledger, message.board, message.seq, theirs)
    } else ledger = ledgers.adopt(ledger, message.board, message.seq)
    authors = entered ?? []
    if (ledger && isOver(status)) ledger = ledgers.clearPending(ledger)
    freeze(message.locked_until === null ? null : Date.parse(message.locked_until))

    if (status === 'active' && (before === 'waiting' || before === 'countdown')) {
      happened('started')
    } else if (isOver(status) && before !== null && !isOver(before)) happened('finished')

    // The partner's cursor is not in the state, and ours may not have reached them.
    sentCell = null
    cursorAt = -Infinity
  }

  function takeAccepted(message: MoveAccepted) {
    if (!ledger || !info) return
    const own = message.player_id === info.you
    const before = ledger.confirmed.grid
    const { ledger: next, verdict } = ledgers.accept(
      ledger,
      {
        moveId: message.move_id,
        seq: message.seq,
        changes: message.changes,
        filledCells: message.filled_cells,
      },
      !own,
    )
    ledger = next
    if (verdict !== 'old') {
      mistakes = message.mistakes
      if (info.mode === 'coop') {
        authors = [...authors]
        for (const change of message.changes) {
          if (change.digit !== Number(before[change.cell])) {
            authors[change.cell] = change.digit === 0 ? null : message.player_id
          }
        }
      }
    }
    if (own) {
      if (inflight === message.move_id) stopSending()
      const wasFrozen = lockedUntil !== null
      freeze(message.locked_until === null ? null : Date.parse(message.locked_until))
      if (lockedUntil !== null) {
        // Anything typed after the wrong digit would be refused.
        ledger = ledgers.clearPending(ledger)
        if (!wasFrozen) happened('frozen')
      }
    }
    if (verdict === 'diverged') link.resync()
  }

  function takeRejected(message: MoveRejected) {
    if (!ledger) return
    if (inflight === message.move_id) stopSending()
    if (message.reason === 'rate_limited') return later(RATE_WAIT_MS)
    if (message.reason === 'game_not_active') {
      ledger = ledgers.clearPending(ledger)
      if (status === 'active') link.resync()
      return
    }
    ledger = ledgers.drop(ledger, message.move_id)
    if (message.reason === 'cell_filled') happened('partner-faster')
    // The board is then not what it was thought to be.
    else if (message.reason !== 'penalty') link.resync()
  }

  function receive(message: ServerMessage) {
    switch (message.type) {
      case 'joined':
        takeJoined(message)
        break
      case 'state':
        takeState(message)
        channel?.postMessage({ gameId, openedAt })
        break
      case 'player_joined':
        players = [
          ...players.filter((p) => p.player_id !== message.player.player_id),
          { ...message.player, quit: false },
        ]
        happened('partner-joined')
        break
      case 'player_left':
        setPlayer(message.player_id, { connected: false })
        partnerCell = null
        if (!isOver(status)) happened('partner-left')
        break
      case 'player_reconnected':
        setPlayer(message.player_id, { connected: true, quit: false })
        if (!isOver(status)) happened('partner-back')
        sentCell = null
        break
      case 'player_quit':
        partnerCell = null
        happened('partner-quit')
        if (status === 'waiting' || status === 'countdown') {
          players = players.filter((p) => p.player_id !== message.player_id)
        } else {
          setPlayer(message.player_id, { connected: false, quit: true })
          if (isOver(status)) rematch = { ...rematch, theirs: false, gone: true }
        }
        break
      case 'player_ready':
        setPlayer(message.player_id, { ready: message.ready })
        break
      case 'countdown':
        status = 'countdown'
        startsAt = Date.parse(message.starts_at)
        happened('countdown')
        break
      case 'countdown_cancelled':
        status = 'waiting'
        startsAt = null
        readyBy = message.ready_by === null ? null : Date.parse(message.ready_by)
        happened('countdown-cancelled')
        break
      case 'move_accepted':
        takeAccepted(message)
        break
      case 'move_rejected':
        takeRejected(message)
        break
      case 'opponent_progress':
        opponent = { filled: message.filled_cells, mistakes: message.mistakes }
        break
      case 'partner_cursor':
        partnerCell = message.cell
        break
      case 'finished':
        status = message.status
        results = message.results
        xp = message.xp
        elapsedMs = startsAt === null ? 0 : Math.max(0, serverNow() - startsAt)
        if (ledger) ledger = ledgers.clearPending(ledger)
        stopSending()
        freeze(null)
        partnerCell = null
        happened('finished')
        break
      case 'rematch_requested':
        rematch = { ...rematch, theirs: true }
        happened('rematch-offered')
        break
      case 'rematch_ready':
        rematch = { ...rematch, ready: { gameId: message.game_id, joinCode: message.join_code } }
        break
      case 'reaction':
        takeReaction(message.reaction, message.cell)
        break
      case 'reaction_refused':
        sentReaction = null
        holdReactions(message.retry_after_ms)
        break
      case 'match_closed':
        closed = message.reason
        break
      case 'error':
        if (message.code === 'service_unavailable') {
          if (info) setPlayer(info.you, { ready: false })
          rematch = { ...rematch, mine: false }
          happened('no-puzzles')
        } else if (message.code === 'game_not_active' && rematch.mine) {
          rematch = { ...rematch, mine: false, theirs: false, gone: true }
        }
        break
    }
    pump()
    sendCursor()
    changed()
  }

  function queue(entry: ledgers.Pending): boolean {
    if (disposed || !ledger || status !== 'active' || lockedUntil !== null) return false
    // Nothing new while cut off: it could overwrite what the partner does meanwhile.
    if (link.state() !== 'open' || link.stopped()) return false
    if (ledger.pending.length >= MAX_PENDING) return false
    ledger = ledgers.push(ledger, entry)
    pump()
    changed()
    return true
  }

  const connected = () => link.state() === 'open' && !link.stopped()

  return {
    gameId,
    get: () => snapshot,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    start: link.start,
    move: (action: MoveAction) => queue({ id: newId(), action }),
    restore: (targets: Targets, since: number) =>
      queue(info?.mode === 'coop' ? { targets, since } : { targets }),
    isWrong: (cell: number, digit: number) =>
      ledger !== null && ledgers.isKnownWrong(ledger, cell, digit),
    stamp: () => ledger?.others ?? 0,
    changedSince: (cell: number, since: number) =>
      ledger !== null && ledgers.changedByOthers(ledger, cell, since),
    nothingToUndo() {
      happened('nothing-to-undo')
      changed()
    },
    setReady(ready: boolean) {
      if (!connected() || !info || (status !== 'waiting' && status !== 'countdown')) return
      if (!link.send({ type: 'ready', ready })) return
      setPlayer(info.you, { ready })
      changed()
    },
    ready: () => me()?.ready ?? false,
    cursor(cell: CellIndex | null) {
      myCell = cell
      if (connected()) sendCursor()
    },
    giveUp() {
      link.send({ type: 'give_up' })
    },
    /** The server closes the connection, which is then `left`. */
    leave: () => link.send({ type: 'leave' }),
    react(sent: ReactionId, cell: CellIndex | null = null): boolean {
      if (!connected() || reactTimer !== undefined) return false
      if (sent === 'look_here' && cell === null) return false
      if (!link.send({ type: 'react', reaction: sent, cell })) return false
      sentReaction = sent
      holdReactions(REACT_GAP_MS)
      changed()
      return true
    },
    setMuted(value: boolean) {
      muted = value
      storeMuted(gameId, value)
      if (value) dropReaction()
      changed()
    },
    dismissReaction() {
      dropReaction()
      changed()
    },
    askRematch() {
      if (!connected() || rematch.gone || !link.send({ type: 'rematch' })) return
      rematch = { ...rematch, mine: true }
      changed()
    },
    /** After `left`, `replaced` and the like: joins again. */
    restart: link.restart,
    retryNow: link.retryNow,
    dispose() {
      disposed = true
      stopSending()
      clearTimeout(thaw)
      clearTimeout(cursorTimer)
      clearTimeout(reactionTimer)
      clearTimeout(reactTimer)
      channel?.close()
      link.dispose()
      listeners.clear()
    },
  }
}

export type LiveGame = ReturnType<typeof createLiveGame>
