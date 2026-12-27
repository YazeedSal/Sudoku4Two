import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { friendlyMessage } from '../api/messages'
import type { Me } from '../contract/rest'
import { Field, PasswordField, Submit } from '../forms/Field'
import { rejectedFields, useForm } from '../forms/useForm'
import {
  checkGiven,
  checkName,
  checkNewPassword,
  NAME_ERROR,
  PASSWORD_ERROR,
  PASSWORD_HINT,
} from '../forms/validate'
import { Page } from '../layout/Page'
import { UnsentWarning } from '../offline/UnsentWarning'
import { NotificationsPanel } from '../push/NotificationsPanel'
import { withNext } from '../safePath'
import { useSession } from '../session/context'
import { focusOnShow } from './focusOnShow'

export function AccountPage() {
  const { session, refresh } = useSession()
  /** What just happened, after the person is no longer signed in. */
  const [left, setLeft] = useState('')

  return (
    <Page title="Your account">
      {session.status === 'loading' && <p>Loading…</p>}
      {session.status === 'unreachable' && (
        <div className="notice">
          <p>We cannot reach the server. Check your internet connection and try again.</p>
          <button type="button" onClick={() => void refresh()}>
            Try again
          </button>
        </div>
      )}
      {session.status === 'none' && (
        <>
          {(left || session.ended) && (
            <p className="notice" tabIndex={-1} ref={focusOnShow}>
              {left || 'You were signed out. Please sign in again.'}
            </p>
          )}
          <p>You are not signed in.</p>
          <Link to={withNext('/sign-in', '/account')} className="button-link">
            Sign in
          </Link>
          <div className="links">
            <Link to={withNext('/sign-up', '/account')}>Create an account</Link>
          </div>
        </>
      )}
      {session.status === 'signed-in' && (
        <div className="links">
          <Link to="/profile">Your profile and statistics</Link>
        </div>
      )}
      {session.status === 'signed-in' &&
        (session.user.is_guest ? (
          <Guest key={session.user.user_id} user={session.user} onLeft={setLeft} />
        ) : (
          <Account key={session.user.user_id} user={session.user} onLeft={setLeft} />
        ))}
    </Page>
  )
}

interface Props {
  user: Me
  onLeft: (what: string) => void
}

function Guest({ user, onLeft }: Props) {
  return (
    <>
      <div className="notice">
        <p>
          <strong>You are playing as a guest.</strong> Sign up to keep your progress and use it on
          your other devices.
        </p>
        <Link to={withNext('/sign-up', '/account')} className="button-link">
          Sign up and keep my progress
        </Link>
      </div>
      <NameForm user={user} />
      <div className="links">
        <Link to={withNext('/sign-in', '/account')}>I already have an account</Link>
      </div>
      <Delete user={user} onLeft={onLeft} />
    </>
  )
}

function Account({ user, onLeft }: Props) {
  return (
    <>
      <dl className="details">
        <dt>Username</dt>
        <dd>{user.username}</dd>
        <dt>Email</dt>
        <dd>{user.email}</dd>
      </dl>
      <NameForm user={user} />
      <NotificationsPanel />
      <PasswordForm user={user} />
      <SignOut onLeft={onLeft} />
      <Delete user={user} onLeft={onLeft} />
    </>
  )
}

function NameForm({ user }: { user: Me }) {
  const { changeDisplayName } = useSession()
  const [saved, setSaved] = useState(false)
  const form = useForm({
    initial: { name: user.display_name },
    check: ({ name }) => ({ name: checkName(name.trim()) }),
    async send({ name }) {
      setSaved(false)
      await changeDisplayName(name.trim())
      setSaved(true)
    },
    fieldError: (error) => rejectedFields(error, { new_display_name: ['name', NAME_ERROR] }),
  })
  const field = form.field('name')

  return (
    <section className="panel" aria-labelledby="name-title">
      <h2 id="name-title">Display name</h2>
      <form className="form" {...form.props}>
        <Field
          label="Name other players see"
          autoComplete="nickname"
          required
          {...field}
          onChange={(value) => {
            setSaved(false)
            field.onChange(value)
          }}
        />
        <p className="status" role="status">
          {saved && 'Your name is saved.'}
        </p>
        <Submit busy={form.busy} failure={form.failure} busyText="Saving…">
          Save name
        </Submit>
      </form>
    </section>
  )
}

function PasswordForm({ user }: { user: Me }) {
  const { changePassword } = useSession()
  const [saved, setSaved] = useState(false)
  const form = useForm({
    initial: { current: '', password: '' },
    check: ({ current, password }) => ({
      current: checkGiven(current, 'Enter your current password.'),
      password: checkNewPassword(password),
    }),
    async send({ current, password }) {
      setSaved(false)
      await changePassword({ current_password: current, new_password: password })
      form.reset()
      setSaved(true)
    },
    fieldError(error) {
      if (error.code === 'invalid_credentials') {
        return { current: 'That password is not correct.' }
      }
      return rejectedFields(error, {
        current_password: ['current', 'Check your current password.'],
        new_password: ['password', PASSWORD_ERROR],
      })
    },
  })

  return (
    <section className="panel" aria-labelledby="password-title">
      <h2 id="password-title">Change password</h2>
      <form className="form" {...form.props}>
        {/* Tells password managers which saved password this changes. */}
        <input
          className="visually-hidden"
          type="text"
          autoComplete="username"
          value={user.username ?? ''}
          readOnly
          tabIndex={-1}
          aria-hidden="true"
        />
        <PasswordField
          label="Current password"
          autoComplete="current-password"
          required
          {...form.field('current')}
        />
        <PasswordField
          label="New password"
          hint={PASSWORD_HINT}
          autoComplete="new-password"
          required
          {...form.field('password')}
        />
        <p className="status" role="status">
          {saved && 'Your password is changed. Your other devices are signed out.'}
        </p>
        <Submit busy={form.busy} failure={form.failure} busyText="Changing…">
          Change password
        </Submit>
      </form>
    </section>
  )
}

function SignOut({ onLeft }: { onLeft: (what: string) => void }) {
  const { signOut, signOutEverywhere } = useSession()
  const [failure, setFailure] = useState('')
  const busy = useRef(false)

  async function leave(action: () => Promise<void>, done: string) {
    if (busy.current) return
    busy.current = true
    setFailure('')
    try {
      await action()
      onLeft(done)
    } catch (error) {
      setFailure(friendlyMessage(error))
    } finally {
      busy.current = false
    }
  }

  return (
    <section className="panel" aria-labelledby="sign-out-title">
      <h2 id="sign-out-title">Sign out</h2>
      <UnsentWarning />
      <button type="button" onClick={() => void leave(signOut, 'You are signed out.')}>
        Sign out
      </button>
      <button
        type="button"
        onClick={() => void leave(signOutEverywhere, 'You are signed out on every device.')}
      >
        Sign out on all devices
      </button>
      <p className="form-error" role="alert">
        {failure}
      </p>
    </section>
  )
}

function Delete({ user, onLeft }: Props) {
  const [open, setOpen] = useState(false)
  const [asked, setAsked] = useState(false)
  const opener = useRef<HTMLButtonElement>(null)
  const what = user.is_guest ? 'guest data' : 'account'

  // Cancelling puts the focus back where it was.
  useEffect(() => {
    if (!open && asked) opener.current?.focus()
  }, [open, asked])

  return (
    <section className="panel" aria-labelledby="delete-title">
      <h2 id="delete-title">Delete your {what}</h2>
      {open ? (
        <ConfirmDelete user={user} onLeft={onLeft} onCancel={() => setOpen(false)} />
      ) : (
        <button
          type="button"
          ref={opener}
          onClick={() => {
            setOpen(true)
            setAsked(true)
          }}
        >
          Delete my {what}…
        </button>
      )}
    </section>
  )
}

function ConfirmDelete({ user, onLeft, onCancel }: Props & { onCancel: () => void }) {
  const { deleteAccount } = useSession()
  const guest = user.is_guest
  const form = useForm({
    initial: { password: '' },
    check: ({ password }) => ({
      password: guest ? undefined : checkGiven(password, 'Enter your password.'),
    }),
    async send({ password }) {
      await deleteAccount(guest ? null : password)
      onLeft(guest ? 'Your guest data is deleted.' : 'Your account is deleted.')
    },
    fieldError: (error) =>
      error.code === 'invalid_credentials' ? { password: 'That password is not correct.' } : null,
  })

  return (
    <form className="form" {...form.props}>
      <p className="notice" tabIndex={-1} ref={focusOnShow}>
        <span>
          This removes your {guest ? 'guest player' : 'account'} and all its progress.{' '}
          <strong>It cannot be undone.</strong>
        </span>
      </p>
      {!guest && (
        <PasswordField
          label="Your password"
          autoComplete="current-password"
          required
          {...form.field('password')}
        />
      )}
      <Submit busy={form.busy} failure={form.failure} busyText="Deleting…" danger>
        {guest ? 'Delete my guest data for good' : 'Delete my account for good'}
      </Submit>
      <button type="button" onClick={onCancel}>
        Cancel
      </button>
    </form>
  )
}
