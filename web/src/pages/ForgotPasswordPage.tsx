import { useState } from 'react'
import { Link } from 'react-router'
import { api, ApiError } from '../api/client'
import { Field, Submit } from '../forms/Field'
import { rejectedFields, useForm } from '../forms/useForm'
import { checkEmail, EMAIL_ERROR } from '../forms/validate'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { Contact } from './Contact'
import { focusOnShow } from './focusOnShow'
import { useNext } from './useNext'

export function ForgotPasswordPage() {
  const next = useNext()
  const [sent, setSent] = useState(false)
  const [unavailable, setUnavailable] = useState(false)
  const form = useForm({
    initial: { email: '' },
    check: ({ email }) => ({ email: checkEmail(email.trim()) }),
    async send({ email }) {
      try {
        await api('requestPasswordReset', { body: { email: email.trim() } })
        setSent(true)
      } catch (error) {
        if (!(error instanceof ApiError && error.code === 'email_unavailable')) throw error
        setUnavailable(true)
      }
    },
    fieldError: (error) => rejectedFields(error, { email: ['email', EMAIL_ERROR] }),
  })

  return (
    <Page title="Forgot your password?">
      {unavailable ? (
        <div className="notice" tabIndex={-1} ref={focusOnShow}>
          <p>
            This site cannot send emails at the moment, so no link was sent and a password cannot be
            reset here.
          </p>
          <Contact />
        </div>
      ) : sent ? (
        // The same whether or not there is an account: this page must not tell.
        <p className="notice" tabIndex={-1} ref={focusOnShow}>
          If there is an account with that email, we have sent it a link to choose a new password.
          The link works once, and only for a short time.
        </p>
      ) : (
        <>
          <p>Enter your email and we will send you a link to choose a new password.</p>
          <form className="form" {...form.props}>
            <Field
              label="Email"
              type="email"
              autoComplete="email"
              autoCapitalize="none"
              required
              {...form.field('email')}
            />
            <Submit busy={form.busy} failure={form.failure} busyText="Sending…">
              Send the link
            </Submit>
          </form>
        </>
      )}
      <div className="links">
        <Link to={withNext('/sign-in', next)}>Back to sign in</Link>
      </div>
    </Page>
  )
}
