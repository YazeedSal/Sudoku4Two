import { useEffect, useId, useRef, useState } from 'react'
import { Link } from 'react-router'
import { api, ApiError } from '../api/client'
import type { Friend, Id } from '../contract/rest'
import { useSocial } from './context'
import { socialMessage } from './messages'
import { PlayerName } from './PlayerName'
import { readList, writeList } from './stored'
import { sortFriends, statusText } from './words'
import './social.css'

/**
 * Asking friends into a waiting room. It is one button until opened, so that it takes little
 * room there. Visitors and guests have no friends and see nothing.
 */
export function InviteFriends({ gameId }: { gameId: Id }) {
  const { userId, data } = useSocial()
  const [open, setOpen] = useState(false)
  const id = useId()
  if (!userId) return null
  const online = data?.friends.filter((friend) => friend.status.state !== 'offline').length ?? 0
  return (
    <div className="invite-friends">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        Invite from your friends{online > 0 && ` (${online} online)`}
      </button>
      <div id={id} className="invite-list">
        {open && <Invite key={`${userId}/${gameId}`} userId={userId} gameId={gameId} />}
      </div>
    </div>
  )
}

function Invite({ userId, gameId }: { userId: Id; gameId: Id }) {
  const { data, error, refresh } = useSocial()
  const key = `s4t.asked.${userId}.${gameId}`
  const [asked, setAsked] = useState(() => new Set(readList(key)))
  /** Why nobody can be invited any more. */
  const [closed, setClosed] = useState('')
  const [failure, setFailure] = useState('')
  const sending = useRef(new Set<Id>())

  useEffect(() => {
    void refresh()
  }, [refresh])

  async function invite({ player }: Friend) {
    if (sending.current.has(player.public_id)) return
    sending.current.add(player.public_id)
    setFailure('')
    try {
      await api('sendRoomInvite', { body: { public_id: player.public_id, game_id: gameId } })
      writeList(key, [...readList(key), player.public_id])
      setAsked(new Set(readList(key)))
    } catch (problem) {
      const code = problem instanceof ApiError ? problem.code : null
      if (code === 'room_full' || code === 'game_not_active') {
        setClosed(socialMessage(problem, 'invite'))
      } else if (code === 'not_found') {
        // The room or the friendship is gone; the list says which.
        const found = await api('getSocial').catch(() => null)
        void refresh()
        if (found && !found.friends.some((f) => f.player.public_id === player.public_id)) {
          setFailure(socialMessage(problem, 'friend'))
        } else {
          setClosed(socialMessage(problem, 'invite'))
        }
      } else {
        setFailure(socialMessage(problem, 'invite'))
      }
    } finally {
      sending.current.delete(player.public_id)
    }
  }

  if (!data) {
    return <p role="status">{error ? socialMessage(error, 'other') : 'Loading your friends.'}</p>
  }
  if (data.friends.length === 0) {
    return (
      <p>
        You have no friends here yet. <Link to="/friends">Add friends</Link>
      </p>
    )
  }
  return (
    <>
      {closed && (
        <p className="status" role="status">
          {closed}
        </p>
      )}
      <p className="form-error" role="alert">
        {failure}
      </p>
      <ul className="people">
        {sortFriends(data.friends).map((friend) => {
          const { player, status } = friend
          const done = asked.has(player.public_id)
          return (
            <li key={player.public_id}>
              <PlayerName player={player} />
              <p className={status.state === 'offline' ? 'presence presence-off' : 'presence'}>
                {statusText(status)}
              </p>
              <div className="row-actions">
                {done ? (
                  // Stays a button, so that the focus is not lost.
                  <button type="button" aria-disabled="true">
                    Invited {player.display_name}
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={Boolean(closed)}
                    aria-label={`Invite ${player.display_name}`}
                    onClick={() => void invite(friend)}
                  >
                    Invite
                  </button>
                )}
              </div>
            </li>
          )
        })}
      </ul>
      <p className="hint">Friends who are offline see it if they come while the room is open.</p>
    </>
  )
}
