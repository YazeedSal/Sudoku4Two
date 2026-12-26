import { useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { api, ApiError } from '../api/client'
import type { RoomInvite } from '../contract/rest'
import { rememberSeat } from '../live/seats'
import { useSocial } from './context'
import { socialMessage } from './messages'

/** Joining and putting aside an invite, from the notice and from the friends page. */
export function useInviteActions() {
  const { userId, handle, refresh } = useSocial()
  const navigate = useNavigate()
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const running = useRef(false)

  async function run(action: () => Promise<void>) {
    if (running.current) return false
    running.current = true
    setBusy(true)
    setFailure('')
    try {
      await action()
      return true
    } catch (error) {
      setFailure(socialMessage(error, 'join'))
      // Over: it goes away with the next answer. Anything else can be tried again.
      if (error instanceof ApiError && error.code === 'not_found') void refresh()
      return false
    } finally {
      running.current = false
      setBusy(false)
    }
  }

  return {
    busy,
    failure,
    join: (invite: RoomInvite) =>
      run(async () => {
        const target = await api('acceptRoomInvite', { params: { invite_id: invite.invite_id } })
        handle(invite.invite_id)
        // Accepting is the choice to join: the room's page must not ask again.
        if (userId) rememberSeat(userId, target.game_id, { mode: target.mode })
        navigate(`/live/${target.game_id}`)
      }),
    dismiss: (invite: RoomInvite) =>
      run(async () => {
        await api('dismissRoomInvite', { params: { invite_id: invite.invite_id } })
        handle(invite.invite_id)
        await refresh()
      }),
  }
}
