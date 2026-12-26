import { friendlyMessage } from '../api/messages'
import { ApiError } from '../api/client'
import { useSession } from '../session/context'
import { LoadFailed } from './LoadFailed'

/** What a page shows while it does not know yet who is asking. */
export function SessionWait() {
  const { session, refresh } = useSession()
  if (session.status === 'unreachable') {
    return (
      <LoadFailed
        message={friendlyMessage(new ApiError('network_error', ''))}
        onRetry={() => void refresh()}
      />
    )
  }
  return <p role="status">Loading…</p>
}
