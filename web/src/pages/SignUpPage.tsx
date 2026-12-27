import { Link, useNavigate } from 'react-router'
import { ApiError } from '../api/client'
import { Field, PasswordField, Submit } from '../forms/Field'
import { rejectedFields, useForm } from '../forms/useForm'
import {
  checkEmail,
  checkNewPassword,
  checkUsername,
  EMAIL_ERROR,
  PASSWORD_ERROR,
  PASSWORD_HINT,
  USERNAME_ERROR,
  USERNAME_HINT,
} from '../forms/validate'
import { Page } from '../layout/Page'
import { withNext } from '../safePath'
import { useSession } from '../session/context'
import { focusOnShow } from './focusOnShow'
import { useNext } from './useNext'

export function SignUpPage() {
  const { session, signUp, refresh } = useSession()
  const navigate = useNavigate()
  const next = useNext()
  const user = session.status === 'signed-in' ? session.user : null

  const form = useForm({
    initial: { username: '', email: '', password: '' },
    check: (values) => ({
      username: checkUsername(values.username.trim()),
      email: checkEmail(values.email.trim()),
      password: checkNewPassword(values.password),
    }),
    async send({ username, email, password }) {
      try {
        await signUp({ username: username.trim(), email: email.trim(), password })
      } catch (error) {
        // Signed in somewhere else in the meantime: show who.
        if (error instanceof ApiError && error.code === 'already_signed_in') void refresh()
        throw error
      }
      navigate(next ?? '/', { replace: true })
    },
    fieldError(error) {
      if (error.code === 'username_taken') {
        return { username: 'That username is taken. Please choose another one.' }
      }
      if (error.code === 'email_taken') {
        return { email: 'There is already an account with this email. Try signing in.' }
      }
      return rejectedFields(error, {
        username: ['username', USERNAME_ERROR],
        email: ['email', EMAIL_ERROR],
        password: ['password', PASSWORD_ERROR],
      })
    },
  })

  if (user && !user.is_guest && !form.busy) {
    return (
      <Page title="Create an account">
        <p className="notice" tabIndex={-1} ref={focusOnShow}>
          You are signed in as {user.display_name}. To make another account, sign out first.
        </p>
        <div className="links">
          <Link to="/account">Your account</Link>
        </div>
      </Page>
    )
  }

  return (
    <Page title="Create an account">
      {user?.is_guest && (
        <p className="notice">
          Your progress is kept: your guest player, {user.display_name}, becomes your account.
        </p>
      )}
      <form className="form" {...form.props}>
        <Field
          label="Username"
          hint={USERNAME_HINT}
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          required
          {...form.field('username')}
        />
        <Field
          label="Email"
          type="email"
          hint="Only used to reset your password"
          autoComplete="email"
          autoCapitalize="none"
          required
          {...form.field('email')}
        />
        <PasswordField
          label="Password"
          hint={PASSWORD_HINT}
          autoComplete="new-password"
          required
          {...form.field('password')}
        />
        <p>
          By creating an account you agree to the <Link to="/terms">terms</Link>. The{' '}
          <Link to="/privacy">privacy page</Link> says what is stored.
        </p>
        <Submit
          busy={form.busy}
          failure={form.failure}
          busyText="Creating your account…"
          disabled={session.status === 'loading'}
        >
          Create account
        </Submit>
      </form>
      <div className="links">
        <Link to={withNext('/sign-in', next)}>I already have an account</Link>
      </div>
    </Page>
  )
}
