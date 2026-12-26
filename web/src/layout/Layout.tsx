import { useEffect, useRef } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { safePath, withNext } from '../safePath'
import { useSession } from '../session/context'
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
        <nav aria-label="Main">
          <NavLink to="/levels">Levels</NavLink>
          <NavLink to="/practice" className="nav-practice">Practice</NavLink>
          <NavLink to="/tournaments">Tournaments</NavLink>
        </nav>
        <AccountLink />
      </header>
      <main className="app" id="content" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  )
}
