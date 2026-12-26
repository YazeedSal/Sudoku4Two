import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, ApiError } from '../api/client'
import type { Id, SocialOverview } from '../contract/rest'
import { useSession } from '../session/context'
import { SocialContext } from './context'
import { readList, writeList } from './stored'
import { inviteText } from './words'

export const POLL_MS = 25_000
/** After errors the wait doubles, up to this. */
export const MAX_POLL_MS = 200_000

interface Answer {
  userId: Id
  data: SocialOverview | null
  error: unknown
  /** Invites that were joined or put aside. */
  handled: string[]
}

const handledKey = (userId: Id) => `s4t.invites.handled.${userId}`
const announcedKey = (userId: Id) => `s4t.invites.announced.${userId}`

/**
 * The one poll of `GET /api/social` for the whole site: only while signed in with an account,
 * not in a hidden tab, and slower while it fails.
 */
export function SocialProvider({ children }: { children: ReactNode }) {
  const { session } = useSession()
  const userId =
    session.status === 'signed-in' && !session.user.is_guest ? session.user.user_id : null
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [announcement, setAnnouncement] = useState({ userId: '', text: '' })
  const ask = useRef<() => Promise<void>>(async () => {})

  useEffect(() => {
    if (!userId) return
    const announced = new Set(readList(announcedKey(userId)))
    let timer: ReturnType<typeof setTimeout> | undefined
    let request: AbortController | null = null
    let failures = 0

    function announce(data: SocialOverview) {
      const put = new Set(readList(handledKey(userId!)))
      const fresh = data.invites.filter((i) => !announced.has(i.invite_id) && !put.has(i.invite_id))
      if (fresh.length > 0) {
        for (const invite of fresh) announced.add(invite.invite_id)
        writeList(announcedKey(userId!), announced)
        setAnnouncement({ userId: userId!, text: fresh.map(inviteText).join(' ') })
      } else if (data.invites.length === 0) {
        setAnnouncement({ userId: userId!, text: '' })
      }
    }

    // Only the latest request counts: an older answer must not replace a newer one.
    async function poll() {
      clearTimeout(timer)
      request?.abort()
      if (document.visibilityState === 'hidden') return
      const mine = (request = new AbortController())
      let wait = POLL_MS
      try {
        const data = await api('getSocial', { signal: mine.signal })
        if (mine.signal.aborted) return
        failures = 0
        setAnswer({ userId: userId!, data, error: null, handled: readList(handledKey(userId!)) })
        announce(data)
      } catch (error) {
        if (mine.signal.aborted) return
        failures++
        wait = Math.min(POLL_MS * 2 ** failures, MAX_POLL_MS)
        if (error instanceof ApiError && error.retryAfter !== null) {
          wait = Math.max(wait, error.retryAfter * 1000)
        }
        setAnswer((before) => ({
          userId: userId!,
          data: before?.userId === userId ? before.data : null,
          error,
          handled: readList(handledKey(userId!)),
        }))
      }
      timer = setTimeout(() => void poll(), wait)
    }

    function onVisibility() {
      if (document.visibilityState === 'hidden') {
        clearTimeout(timer)
        request?.abort()
      } else {
        void poll()
      }
    }

    ask.current = poll
    document.addEventListener('visibilitychange', onVisibility)
    void poll()
    return () => {
      ask.current = async () => {}
      document.removeEventListener('visibilitychange', onVisibility)
      clearTimeout(timer)
      request?.abort()
      // Nothing of one player is left for the next one.
      setAnswer(null)
    }
  }, [userId])

  const refresh = useCallback(() => ask.current(), [])
  const handle = useCallback(
    (inviteId: Id) => {
      if (!userId) return
      const next = new Set([...readList(handledKey(userId)), inviteId])
      writeList(handledKey(userId), next)
      setAnswer((before) => before && { ...before, handled: [...next] })
      setAnnouncement({ userId, text: '' })
    },
    [userId],
  )

  const current = userId && answer?.userId === userId ? answer : null
  const pending = useMemo(
    () => current?.data?.invites.filter((i) => !current.handled.includes(i.invite_id)) ?? [],
    [current],
  )

  return (
    <SocialContext
      value={{
        userId,
        data: current?.data ?? null,
        error: current?.error ?? null,
        refresh,
        pending,
        handle,
        announcement: announcement.userId === userId ? announcement.text : '',
      }}
    >
      {children}
    </SocialContext>
  )
}
