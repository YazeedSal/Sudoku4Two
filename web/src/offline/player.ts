import { useSession } from '../session/context'
import type { Owner } from './store'

/** Who plays offline here: the signed-in player, or the last one while nobody can be asked. */
export function usePlayer(): Owner | null {
  const { session } = useSession()
  if (session.status === 'signed-in') return session.user
  if (session.status === 'unreachable') return session.known ?? null
  return null
}
