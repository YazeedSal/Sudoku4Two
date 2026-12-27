import { Link, useNavigate } from 'react-router'
import { Field, PasswordField, Submit } from '../forms/Field'
import { rejectedFields, useForm } from '../forms/useForm'
import { checkGiven } from '../forms/validate'
import { Page } from '../layout/Page'
import { UnsentWarning } from '../offline/UnsentWarning'
import { withNext } from '../safePath'
import { useSession } from '../session/context'
import { focusOnShow } from './focusOnShow'
import { useNext } from './useNext'

const WHO = 'Enter your email or username.'
const PASSWORD = 'Enter your password.'

export function SignInPage() {
  const { session, signIn, refresh } = useSession()
  const navigate = useNavigate()
  const next = useNext()
  const user = session.status === 'signed-in' ? session.user : null

  const form = useForm({
    initial: { identifier: '', password: '' },
    check: (values) => ({
      identifier: checkGiven(values.identifier.trim(), WHO),
      password: checkGiven(values.password, PASSWORD),
    }),
    async send({ identifier, password }) {
      // Not knowing who this is, a guest could not have been warned. Find out first.
      if (session.status === 'unreachable') {
        const found = await refresh()
        if (found.status === 'signed-in') return
      }
      await signIn({ identifier: identifier.trim(), password })
      navigate(next ?? '/', { replace: true })
    },
    fieldError(error) {
      if (error.code === 'invalid_credentials') {
        return { password: 'Wrong email, username or password.' }
      }
      return rejectedFields(error, {
        identifier: ['identifier', 'Check your email or username.'],
        password: ['password', 'Check your password.'],
      })
    },
  })

  if (user && !user.is_guest && !form.busy) {
    return (
      <Page title="Sign in">
        <p className="notice" tabIndex={-1} ref={focusOnShow}>
          You are signed in as {user.display_name}.
        </p>
        <div className="links">
          <Link to={next ?? '/'}>Continue</Link>
          <Link to="/account">Your account</Link>
        </div>
      </Page>
    )
  }

  return (
    <Page title="Sign in">
      {user?.is_guest && (
        <div className="notice">
          <p>
            <strong>You are playing as a guest ({user.display_name}).</strong> If you sign in to
            another account, this guest’s progress is left behind. It is not added to that account.
          </p>
          <p>
            <Link to={withNext('/sign-up', next)}>Sign up instead to keep your progress</Link>
          </p>
        </div>
      )}
      <UnsentWarning />
      <form className="form" {...form.props}>
        <Field
          label="Email or username"
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          required
          {...form.field('identifier')}
        />
        <PasswordField
          label="Password"
          autoComplete="current-password"
          required
          {...form.field('password')}
        />
        <Submit
          busy={form.busy}
          failure={form.failure}
          busyText="Signing in…"
          disabled={session.status === 'loading'}
        >
          Sign in
        </Submit>
      </form>
      <div className="links">
        <Link to={withNext('/forgot-password', next)}>Forgot your password?</Link>
        <Link to={withNext('/sign-up', next)}>Create an account</Link>
      </div>
    </Page>
  )
}
