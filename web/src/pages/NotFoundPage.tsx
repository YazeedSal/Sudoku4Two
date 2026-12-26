import { Link } from 'react-router'
import { Page } from '../layout/Page'

export function NotFoundPage() {
  return (
    <Page title="Page not found">
      <p>There is nothing at this address.</p>
      <p>
        <Link to="/" className="text-link">
          Go to the home page
        </Link>
      </p>
    </Page>
  )
}
