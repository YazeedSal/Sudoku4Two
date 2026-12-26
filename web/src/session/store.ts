import { api, ApiError, watchRequests } from '../api/client'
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
  | { status: 'unreachable' }
  | { status: 'signed-in'; user: Me }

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
          show({ status: 'unreachable' })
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
      await settled()
      signedIn(await api('signIn', { body }))
    },
    async signUp(body: SignUpRequest) {
      await settled()
      signedIn(await api('signUp', { body }))
    },
    async signOut() {
      await settled()
      await api('signOut')
      set({ status: 'none' })
    },
    async signOutEverywhere() {
      await api('signOutEverywhere')
      set({ status: 'none' })
    },
    async deleteAccount(password: string | null) {
      await api('deleteAccount', { body: { password } })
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
