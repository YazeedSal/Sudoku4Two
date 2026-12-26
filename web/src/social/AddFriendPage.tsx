import { useRef, useState } from 'react'
import { Link, useParams } from 'react-router'
import { api } from '../api/client'
import { Page } from '../layout/Page'
import { focusOnShow } from '../pages/focusOnShow'
import { useSession } from '../session/context'
import { useSocial } from './context'
import { socialMessage } from './messages'
import { NeedsAccount } from './NeedsAccount'
import { SessionWait } from './SessionState'
import './social.css'

/** Where an invite link leads. Nothing is sent until the button is pressed. */
export function AddFriendPage() {
  const { code = '' } = useParams()
  const { session } = useSession()

  return (
    <div className="social">
      <Page title="Add a friend" heading="You got an invite link">
        {session.status === 'loading' || session.status === 'unreachable' ? (
          <SessionWait />
        ) : session.status === 'signed-in' && !session.user.is_guest ? (
          <Send key={`${session.user.user_id}/${code}`} code={code} />
        ) : (
          <NeedsAccount
            guest={session.status === 'signed-in'}
            next={`/friends/add/${encodeURIComponent(code)}`}
          >
            Make an account or sign in to become friends. You will come back here.
          </NeedsAccount>
        )}
      </Page>
    </div>
  )
}

function Send({ code }: { code: string }) {
  const { refresh } = useSocial()
  const [result, setResult] = useState('')
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const sending = useRef(false)

  async function send() {
    if (sending.current) return
    sending.current = true
    setBusy(true)
    setFailure('')
    try {
      const { state, player } = await api('sendFriendRequestByCode', {
        // Some apps change the case of links; codes are upper case.
        body: { invite_code: code.toUpperCase() },
      })
      setResult(
        state === 'friends'
          ? `You and ${player.display_name} are now friends.`
          : `Request sent to ${player.display_name}. It waits until they answer.`,
      )
      void refresh()
    } catch (error) {
      setFailure(socialMessage(error, 'add-by-link'))
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  return (
    <>
      {result ? (
        <p className="notice" tabIndex={-1} ref={focusOnShow}>
          {result}
        </p>
      ) : (
        <>
          <p>Somebody shared this link so that you can become friends.</p>
          <button
            type="button"
            className="button-primary"
            aria-disabled={busy || undefined}
            onClick={() => void send()}
          >
            {busy ? 'Sending…' : 'Send friend request'}
          </button>
        </>
      )}
      <p className="form-error" role="alert">
        {failure}
      </p>
      <div className="links">
        <Link to="/friends">Go to your friends</Link>
      </div>
    </>
  )
}
