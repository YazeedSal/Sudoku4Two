import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { api, ApiError } from '../api/client'
import { PasswordField, Submit } from '../forms/Field'
import { rejectedFields, useForm } from '../forms/useForm'
import { checkNewPassword, PASSWORD_ERROR, PASSWORD_HINT } from '../forms/validate'
import { Page } from '../layout/Page'
import { useSession } from '../session/context'
import { focusOnShow } from './focusOnShow'

type ResetLink =
  | { state: 'ready'; token: string }
  /** No token: the page was opened by hand, or reloaded after the token was removed. */
  | { state: 'missing' }
  | { state: 'dead' }
  | { state: 'done' }

function read(hash: string): ResetLink {
  if (!hash.startsWith('#token=')) return { state: 'missing' }
  const token = hash.slice('#token='.length)
  return /^[A-Za-z0-9_-]{20,128}$/.test(token) ? { state: 'ready', token } : { state: 'dead' }
}

export function ResetPasswordPage() {
  const { pathname, search, hash } = useLocation()
  const navigate = useNavigate()
  const [link, setLink] = useState(() => read(hash))
  // Another link opened in this tab: the page stays, only the fragment changes.
  const [seen, setSeen] = useState(hash)
  if (hash.startsWith('#token=') && hash !== seen) {
    setSeen(hash)
    setLink(read(hash))
  }

  // The token stays in memory only: out of the address bar and the browser's history.
  useEffect(() => {
    if (!hash) return
    navigate({ pathname, search }, { replace: true })
  }, [hash, pathname, search, navigate])

  return (
    <Page title="Choose a new password">
      {link.state === 'ready' && (
        <ResetForm key={link.token} token={link.token} onEnd={(state) => setLink({ state })} />
      )}
      {link.state === 'done' && (
        <>
          <p className="notice" tabIndex={-1} ref={focusOnShow}>
            Your password is changed. You are signed out on every device, so sign in again with the
            new password.
          </p>
          <Link to="/sign-in" className="button-link">
            Sign in
          </Link>
        </>
      )}
      {(link.state === 'missing' || link.state === 'dead') && (
        <>
          <p className="notice" tabIndex={-1} ref={focusOnShow}>
            {link.state === 'dead'
              ? 'This reset link does not work any more. It may have been used already, or be too old.'
              : 'To choose a new password, open the link in the email we sent you.'}
          </p>
          <Link to="/forgot-password" className="button-link">
            Send me a new link
          </Link>
        </>
      )}
    </Page>
  )
}

function ResetForm({ token, onEnd }: { token: string; onEnd: (state: 'done' | 'dead') => void }) {
  const { refresh } = useSession()
  const form = useForm({
    initial: { password: '' },
    check: ({ password }) => ({ password: checkNewPassword(password) }),
    async send({ password }) {
      try {
        await api('resetPassword', { body: { token, new_password: password } })
      } catch (error) {
        const dead =
          error instanceof ApiError &&
          (error.code === 'invalid_token' || error.fields.some((f) => f.field === 'token'))
        if (!dead) throw error
        onEnd('dead')
        return
      }
      // The server has ended every session, perhaps this browser's too.
      void refresh()
      onEnd('done')
    },
    fieldError: (error) =>
      rejectedFields(error, { new_password: ['password', PASSWORD_ERROR] }),
  })

  return (
    <form className="form" {...form.props}>
      <PasswordField
        label="New password"
        hint={PASSWORD_HINT}
        autoComplete="new-password"
        required
        {...form.field('password')}
      />
      <Submit busy={form.busy} failure={form.failure} busyText="Saving…">
        Save new password
      </Submit>
    </form>
  )
}
