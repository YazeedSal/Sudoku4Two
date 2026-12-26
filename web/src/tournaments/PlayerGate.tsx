import type { ReactNode } from 'react'
import { ApiError } from '../api/client'
import { friendlyMessage } from '../api/messages'
import type { Me } from '../contract/rest'
import { Page } from '../layout/Page'
import { useSession } from '../session/context'

/**
 * Shows `children` to a player, and `signedOut` to a visitor. It never makes a guest:
 * only looking at a page must not.
 */
export function PlayerGate({
  title,
  signedOut,
  children,
}: {
  title: string
  signedOut: (ended: boolean) => ReactNode
  children: (user: Me) => ReactNode
}) {
  const { session, refresh } = useSession()
  if (session.status === 'signed-in') return children(session.user)
  if (session.status === 'none') return signedOut(session.ended ?? false)
  return (
    <Page title={title}>
      {session.status === 'loading' ? (
        <p role="status">Loading.</p>
      ) : (
        <>
          <p role="alert">{friendlyMessage(new ApiError('network_error', ''))}</p>
          <button type="button" onClick={() => void refresh()}>
            Try again
          </button>
        </>
      )}
    </Page>
  )
}
