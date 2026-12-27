import { useState } from 'react'
import { Link, Outlet, useLocation } from 'react-router'
import { Page } from '../layout/Page'
import { useSession } from '../session/context'
import { useOffline } from './connection'

function Gate() {
  const offline = useOffline()
  const { session } = useSession()
  const [opened, setOpened] = useState(false)
  // Once shown, a page stays: a game in it handles a lost connection by itself. Until it
  // is known who is asking, it is not known whether there is a connection either.
  if (!opened && !offline && session.status !== 'loading') setOpened(true)
  if (opened || !offline) return <Outlet />
  return (
    <Page title="You are offline">
      <p role="status">
        This page needs a connection. It opens by itself when the server can be reached again.
      </p>
      <p>
        <Link to="/offline" className="button-link">
          Play offline
        </Link>
      </p>
    </Page>
  )
}

/** The route of pages that are of no use without the server. */
export function NeedsConnection() {
  const { pathname } = useLocation()
  return <Gate key={pathname} />
}
