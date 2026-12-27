import { contactEmail } from '../site'

/** Nothing at all if the site was built without an address. */
export function Contact() {
  const email = contactEmail()
  if (!email) return null
  return (
    <p>
      Questions and requests: <a href={`mailto:${email}`}>{email}</a>
    </p>
  )
}
