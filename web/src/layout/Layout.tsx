import { useEffect, useRef } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { LiveBanner } from '../live/LiveBanner'
import { usePushMessages } from '../push/usePushMessages'
import { UpdateNotice } from '../pwa/UpdateNotice'
import { safePath, withNext } from '../safePath'
import { useSession } from '../session/context'
import { InviteAnnouncer, InviteBanner, InviteChip } from '../social/InviteNotice'
import { useBoardShown } from '../social/useBoardShown'
import { Footer } from './Footer'
import { Navigation } from './Navigation'
import { useRouteMeta } from './useRouteMeta'
import './layout.css'

function AccountLink() {
  const { session } = useSession()
  const { pathname, search } = useLocation()

  if (session.status === 'signed-in') {
    return (
      <NavLink
        to="/account"
        className="account-link"
        aria-label={`Your account: ${session.user.display_name}`}
      >
        <span className="account-name">{session.user.display_name}</span>
      </NavLink>
    )
  }
  // Without a connection the name is still known.
  if (session.status === 'unreachable' && session.known) {
    return (
      <NavLink to="/account" className="account-link">
        <span className="account-name">{session.known.display_name}</span>
      </NavLink>
    )
  }
  // Holds its place, so that nothing moves when the answer arrives.
  if (session.status === 'loading') return <span className="account-link" />

  // On the sign-in pages themselves, keep where the person first came from.
  const next = safePath(pathname + search) ?? safePath(new URLSearchParams(search).get('next'))
  return (
    <NavLink to={withNext('/sign-in', next)} className="account-link">
      Sign in
    </NavLink>
  )
}

export function Layout() {
  const { pathname } = useLocation()
  const shown = useRef(pathname)
  // Nothing is put above a board: what would be there waits in the header.
  const board = useBoardShown()
  usePushMessages()
  useRouteMeta()

  // After moving to another page, start reading and tabbing from its heading.
  useEffect(() => {
    if (shown.current === pathname) return
    shown.current = pathname
    document.querySelector<HTMLElement>('main h1')?.focus()
  }, [pathname])

  return (
    <div className={board ? 'site has-board' : 'site'}>
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <header className="site-header">
        <Link to="/" className="wordmark">
          <span className="wordmark-first">Sudoku</span>
          <span className="wordmark-tile">4Two</span>
        </Link>
        <Navigation />
        {board && <LiveBanner compact />}
        <InviteChip />
        <AccountLink />
      </header>
      {!board && <LiveBanner />}
      {!board && <UpdateNotice />}
      <main className="app" id="content" tabIndex={-1}>
        <InviteBanner />
        <Outlet />
      </main>
      {!board && <Footer />}
      <InviteAnnouncer />
    </div>
  )
}
