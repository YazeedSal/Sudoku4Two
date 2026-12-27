import { useDevice } from './useDevice'
import { useSession } from '../session/context'

/**
 * Said before the signed-in player leaves, if offline results have not been sent: they
 * stay on the device for that player, which for a guest means they are lost.
 */
export function UnsentWarning() {
  const { session } = useSession()
  const user = session.status === 'signed-in' ? session.user : null
  const device = useDevice(user?.user_id ?? null)
  const count =
    device?.results.filter((r) => r.userId === user?.user_id && !r.refused).length ?? 0
  if (!user || count === 0) return null
  return (
    <p className="notice" role="status">
      {count} offline {count === 1 ? 'result is' : 'results are'} not sent yet.{' '}
      {user.is_guest
        ? 'A guest cannot be signed in to again: sign up instead to keep them, or wait until they are sent.'
        : 'They stay on this device and are sent when you sign in here again.'}
    </p>
  )
}
