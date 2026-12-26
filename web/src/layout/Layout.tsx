import { useEffect, useRef } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { LiveBanner } from '../live/LiveBanner'
import { safePath, withNext } from '../safePath'
import { useSession } from '../session/context'
import { InviteAnnouncer, InviteBanner, InviteChip } from '../social/InviteNotice'
import { Navigation } from './Navigation'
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

  // After moving to another page, start reading and tabbing from its heading.
  useEffect(() => {
    if (shown.current === pathname) return
    shown.current = pathname
    document.querySelector<HTMLElement>('main h1')?.focus()
  }, [pathname])

  return (
    <div className="site">
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <header className="site-header">
        <Link to="/" className="wordmark">
          Sudoku<span>4Two</span>
        </Link>
        <Navigation />
        <InviteChip />
        <AccountLink />
      </header>
      <LiveBanner />
      <main className="app" id="content" tabIndex={-1}>
        <InviteBanner />
        <Outlet />
      </main>
      <InviteAnnouncer />
    </div>
  )
}
