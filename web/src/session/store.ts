import { api, ApiError, watchRequests } from '../api/client'
import { sendResults } from '../offline/outbox'
import { removePlayer, type Owner } from '../offline/store'
import type {
  ChangePasswordRequest,
  Me,
  SignInRequest,
  SignUpRequest,
} from '../contract/rest'

export type Session =
  | { status: 'loading' }
  /** `ended`: there was a session, and the server no longer knows it. */
  | { status: 'none'; ended?: boolean }
  /** `known`: who played here last, for what works without a connection. */
  | { status: 'unreachable'; known?: Owner }
  | { status: 'signed-in'; user: Me }

// Who is signed in, kept so that a page opened without a connection still knows. No email:
// only what offline play needs.
const KNOWN = 'sudoku4two.player'

function knownPlayer(): Owner | undefined {
  try {
    const stored = JSON.parse(localStorage.getItem(KNOWN) ?? 'null') as Owner | null
    return typeof stored?.user_id === 'string' ? stored : undefined
  } catch {
    return undefined
  }
}

function remember(user: Me | null) {
  try {
    if (!user) return localStorage.removeItem(KNOWN)
    const { user_id, display_name, is_guest } = user
    localStorage.setItem(KNOWN, JSON.stringify({ user_id, display_name, is_guest }))
  } catch {
    // Without storage, offline play asks for a connection first.
  }
}

/**
 * Who is using the site. Changes to it go through here, so that a slow reply about an
 * earlier user never replaces a later one.
 */
export function createSessionStore() {
  let session: Session = { status: 'loading' }
  /** Goes up with every change of user: replies from before it are out of date. */
  let version = 0
  let loading: Promise<Session> | null = null
  let guest: Promise<Me> | null = null
  const listeners = new Set<() => void>()

  function show(next: Session) {
    session = next
    if (next.status === 'signed-in') remember(next.user)
    else if (next.status === 'none') remember(null)
    listeners.forEach((listener) => listener())
  }

  function set(next: Session) {
    version++
    show(next)
  }

  const signedIn = (user: Me) => set({ status: 'signed-in', user })

  /** Asks the server who this is. */
  function refresh(): Promise<Session> {
    const asked = version
    const request = api('getMe').then(
      (user) => {
        if (asked === version) signedIn(user)
      },
      (error: unknown) => {
        if (asked !== version) return
        if (error instanceof ApiError && error.code === 'unauthorized') {
          set({ status: 'none', ended: session.status === 'signed-in' })
        } else if (session.status !== 'signed-in') {
          // A known user stays: one lost request does not sign anyone out.
          show({ status: 'unreachable', known: knownPlayer() })
        }
      },
    )
    const done: Promise<Session> = request.then(() => {
      if (loading === done) loading = null
      return session
    })
    loading = done
    return done
  }

  async function makeGuest(): Promise<Me> {
    if (loading) await loading
    if (session.status === 'unreachable') {
      show({ status: 'loading' })
      await refresh()
    }
    if (session.status === 'signed-in') return session.user
    // If the server is still unreachable, this says why.
    const user = await api('createGuest')
    signedIn(user)
    return user
  }

  /** The current user, or a new guest. Call when play starts, not when a page opens. */
  function ensurePlayer(): Promise<Me> {
    if (session.status === 'signed-in') return Promise.resolve(session.user)
    guest ??= makeGuest().finally(() => {
      guest = null
    })
    return guest
  }

  // A guest being made must not arrive after, and replace, what these do.
  const settled = () => guest?.catch(() => {})

  /** Offline results still waiting are sent while their player is still signed in. */
  async function leaving() {
    await settled()
    if (session.status === 'signed-in') await sendResults(session.user.user_id)
  }

  return {
    get: () => session,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    /** Notices when any request finds that the session is gone. Returns how to stop. */
    watch: () =>
      watchRequests(() => {
        const asked = version
        return () => {
          if (asked === version && session.status === 'signed-in') {
            set({ status: 'none', ended: true })
          }
        }
      }),
    refresh,
    ensurePlayer,
    async signIn(body: SignInRequest) {
      await leaving()
      signedIn(await api('signIn', { body }))
    },
    async signUp(body: SignUpRequest) {
      await settled()
      signedIn(await api('signUp', { body }))
    },
    async signOut() {
      await leaving()
      await api('signOut')
      set({ status: 'none' })
    },
    async signOutEverywhere() {
      await leaving()
      await api('signOutEverywhere')
      set({ status: 'none' })
    },
    async deleteAccount(password: string | null) {
      const userId = session.status === 'signed-in' ? session.user.user_id : null
      await api('deleteAccount', { body: { password } })
      if (userId) await removePlayer(userId).catch(() => {})
      set({ status: 'none' })
    },
    async changeDisplayName(name: string) {
      signedIn(await api('changeDisplayName', { body: { new_display_name: name } }))
    },
    async changePassword(body: ChangePasswordRequest) {
      signedIn(await api('changePassword', { body }))
    },
  }
}

export type SessionStore = ReturnType<typeof createSessionStore>
