import { useEffect, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api, ApiError } from '../api/client'
import { friendlyMessage } from '../api/messages'
import type { Id, Room } from '../contract/rest'
import { DIFFICULTY_NAMES } from '../game/format'
import { Page } from '../layout/Page'
import { useSession } from '../session/context'
import { isCode, tidyCode } from './code'
import { MODE_NAMES } from './names'
import { knowsSeat, rememberSeat } from './seats'
import './live.css'

type Found = Room | 'unknown' | null

const roomTitle = (room: Room) => `${MODE_NAMES[room.mode]}, ${DIFFICULTY_NAMES[room.difficulty].toLowerCase()}`

/** Whether someone new can still take a seat. */
const isFree = (room: Room) => room.status === 'waiting' && room.player_count < 2

async function look(code: string, signal?: AbortSignal): Promise<Room | 'unknown'> {
  try {
    return await api('getRoomByCode', { params: { join_code: code }, signal })
  } catch (error) {
    if (error instanceof ApiError && error.code === 'not_found') return 'unknown'
    throw error
  }
}

function Elsewhere() {
  return (
    <p>
      <Link to="/together" className="text-link">
        Start a room or enter another code
      </Link>
    </p>
  )
}

function Invite({ code }: { code: string }) {
  const { session, ensurePlayer } = useSession()
  const navigate = useNavigate()
  const userId = session.status === 'signed-in' ? session.user.user_id : null
  const [room, setRoom] = useState<Found>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [attempt, setAttempt] = useState(0)

  // Looking needs a player, so a visitor learns what it is only by joining.
  useEffect(() => {
    if (!userId) return
    const abort = new AbortController()
    look(code, abort.signal).then(setRoom, (failure: unknown) => {
      if (!abort.signal.aborted) setError(failure)
    })
    return () => abort.abort()
  }, [code, userId, attempt])

  function open(player: Id, found: Room) {
    rememberSeat(player, found.game_id, { mode: found.mode })
    navigate(`/live/${found.game_id}`)
  }

  async function join() {
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      const player = await ensurePlayer()
      // Asked now: it may have filled since the page opened.
      const found = await look(code)
      setRoom(found)
      if (found !== 'unknown' && (isFree(found) || knowsSeat(player.user_id, found.game_id))) {
        open(player.user_id, found)
        return
      }
    } catch (failure) {
      setError(failure)
    }
    setBusy(false)
  }

  const failed = error !== null && <p role="alert">{friendlyMessage(error)}</p>
  let title = 'You are invited'
  let body: ReactNode

  if (room === 'unknown') {
    title = 'No such room'
    body = (
      <>
        <p>
          There is no room with the code <strong>{code}</strong>. The game may be over, or the code
          mistyped.
        </p>
        <Elsewhere />
      </>
    )
  } else if (room && userId && knowsSeat(userId, room.game_id)) {
    title = roomTitle(room)
    body = (
      <>
        <p>You are in this game.</p>
        <button type="button" className="button-primary" onClick={() => open(userId, room)}>
          Back to the game
        </button>
      </>
    )
  } else if (room && !isFree(room)) {
    title = room.player_count >= 2 ? 'This room is full' : 'This game has started'
    body = (
      <>
        <p>
          {roomTitle(room)}.{' '}
          {room.status === 'waiting' ? 'Both seats are taken.' : 'The game has already started.'}
        </p>
        {userId && (
          <button type="button" onClick={() => open(userId, room)}>
            I am already in this game
          </button>
        )}
        <Elsewhere />
      </>
    )
  } else if (userId && !room) {
    body = error !== null ? (
      <>
        {failed}
        <button
          type="button"
          onClick={() => {
            setError(null)
            setAttempt((n) => n + 1)
          }}
        >
          Try again
        </button>
      </>
    ) : (
      <p role="status">Looking for the room.</p>
    )
  } else {
    if (room) title = roomTitle(room)
    body = (
      <>
        <p>
          A friend invited you to play Sudoku. Room code <strong>{code}</strong>.
        </p>
        {failed}
        <button
          type="button"
          className="button-primary"
          aria-disabled={busy}
          onClick={() => void join()}
        >
          Join game
        </button>
        {!userId && <p className="hint">You play as a guest until you make an account.</p>}
      </>
    )
  }

  return (
    <Page title={title} documentTitle="Invitation">
      {body}
    </Page>
  )
}

export function JoinPage() {
  const { code: text = '' } = useParams()
  const { session } = useSession()
  const code = tidyCode(text)

  if (!isCode(code)) {
    return (
      <Page title="No such room">
        <p>This invite link is not complete. Ask your friend for it again.</p>
        <Elsewhere />
      </Page>
    )
  }
  if (session.status === 'loading') {
    return (
      <Page title="You are invited">
        <p role="status">Looking for the room.</p>
      </Page>
    )
  }
  return <Invite key={code} code={code} />
}
