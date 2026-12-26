import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router'
import type { RoomInvite } from '../contract/rest'
import { useSocial } from './context'
import { useBoardShown } from './useBoardShown'
import { useInviteActions } from './useInviteActions'
import { inviteText } from './words'
import './social.css'

function Notice({ invite, more }: { invite: RoomInvite; more: number }) {
  const { join, dismiss, busy, failure } = useInviteActions()

  async function putAside() {
    // The button is about to disappear: keep the focus in the page.
    if (await dismiss(invite)) {
      document.querySelector<HTMLElement>('main h1')?.focus()
    }
  }

  return (
    <div className="invite-notice">
      <p className="invite-text">{inviteText(invite)}</p>
      <div className="invite-buttons">
        <button
          type="button"
          className="invite-join"
          aria-disabled={busy || undefined}
          onClick={() => void join(invite)}
        >
          Join
        </button>
        <button type="button" aria-disabled={busy || undefined} onClick={() => void putAside()}>
          Not now
        </button>
        {more > 0 && (
          <Link to="/friends" className="invite-more">
            {more} more
          </Link>
        )}
      </div>
      <p className="form-error" role="alert">
        {failure}
      </p>
    </div>
  )
}

/** Above the page, where there is no board. The friends page lists the invites itself. */
function Banner() {
  const { pending } = useSocial()
  const { pathname } = useLocation()
  if (useBoardShown() || pathname === '/friends') return null
  return (
    <section className="invite-banner" aria-label="Invitation">
      <Notice key={pending[0].invite_id} invite={pending[0]} more={pending.length - 1} />
    </section>
  )
}

/** In the header, where there is a board: it covers nothing until it is opened. */
function Chip() {
  const { pending } = useSocial()
  const location = useLocation()
  const [openOn, setOpenOn] = useState<string | null>(null)
  const open = openOn === location.key
  const button = useRef<HTMLButtonElement>(null)
  const box = useRef<HTMLDivElement>(null)
  const board = useBoardShown()

  useEffect(() => {
    if (!open) return
    const outside = (event: Event) => {
      if (!box.current?.contains(event.target as Node)) setOpenOn(null)
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [open])

  if (!board) return null
  return (
    <div
      className="invite-chip"
      ref={box}
      onKeyDown={(event) => {
        if (event.key !== 'Escape' || !open) return
        setOpenOn(null)
        button.current?.focus()
      }}
    >
      <button
        type="button"
        ref={button}
        aria-label={`Invite, ${pending.length} new`}
        aria-expanded={open}
        onClick={() => setOpenOn(open ? null : location.key)}
      >
        Invite
        <span className="count" aria-hidden="true">
          {pending.length}
        </span>
      </button>
      {open && (
        <div className="invite-popup">
          <Notice key={pending[0].invite_id} invite={pending[0]} more={pending.length - 1} />
        </div>
      )}
    </div>
  )
}

export function InviteBanner() {
  return useSocial().pending.length > 0 ? <Banner /> : null
}

export function InviteChip() {
  return useSocial().pending.length > 0 ? <Chip /> : null
}

/** Always in the page, so that new text is read out. It takes no room and no focus. */
export function InviteAnnouncer() {
  return (
    <p className="visually-hidden" role="status">
      {useSocial().announcement}
    </p>
  )
}
