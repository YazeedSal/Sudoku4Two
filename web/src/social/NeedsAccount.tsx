import { Link } from 'react-router'
import { withNext } from '../safePath'

/** For visitors and guests, who come back to `next` once they have an account. */
export function NeedsAccount({
  guest,
  next,
  children,
}: {
  guest: boolean
  next: string
  children: string
}) {
  return (
    <div className="notice">
      <p>
        {children}
        {guest && ' Your progress as a guest is kept.'}
      </p>
      <Link to={withNext('/sign-up', next)} className="button-link">
        Create an account
      </Link>
      <div className="links">
        <Link to={withNext('/sign-in', next)}>I already have an account</Link>
      </div>
    </div>
  )
}
