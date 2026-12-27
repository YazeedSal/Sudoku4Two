import { Link, useLocation } from 'react-router'

/** Where the game is: nothing is put under it. */
const GAME_PAGES = /^\/(practice|play|live|offline\/play|tournaments\/[^/]+\/play)(\/|$)/

export function Footer() {
  const { pathname } = useLocation()
  if (GAME_PAGES.test(pathname)) return null
  return (
    <footer className="site-footer">
      <Link to="/privacy">Privacy</Link>
      <Link to="/terms">Terms</Link>
    </footer>
  )
}
