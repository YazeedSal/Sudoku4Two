import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useLocation, useSearchParams } from 'react-router'
import { api, ApiError } from '../api/client'
import type { Friend, FriendRequest, PlayerCard, SocialSettings } from '../contract/rest'
import { Field, Submit } from '../forms/Field'
import { useForm } from '../forms/useForm'
import { checkUsername } from '../forms/validate'
import { Page } from '../layout/Page'
import { useSession } from '../session/context'
import { Confirm } from './Confirm'
import { useSocial } from './context'
import { LoadFailed } from './LoadFailed'
import { socialMessage, type Doing } from './messages'
import { NeedsAccount } from './NeedsAccount'
import { PlayerName } from './PlayerName'
import { SessionWait } from './SessionState'
import { useInviteActions } from './useInviteActions'
import { useLoad } from './useLoad'
import { inviteText, sortFriends, statusText } from './words'
import './social.css'

export function FriendsPage() {
  const { session } = useSession()
  // Kept through signing in, so that a pressed notification still leads to its invite.
  const next = `/friends${useLocation().search}`
  return (
    <div className="social">
      <Page title="Friends">
        {session.status === 'loading' || session.status === 'unreachable' ? (
          <SessionWait />
        ) : session.status === 'signed-in' && !session.user.is_guest ? (
          <Friends key={session.user.user_id} />
        ) : (
          <>
            {session.status === 'none' && session.ended && <p>You were signed out.</p>}
            <NeedsAccount guest={session.status === 'signed-in'} next={next}>
              You need an account to have friends, see who is online and invite them to play.
            </NeedsAccount>
          </>
        )}
      </Page>
    </div>
  )
}

interface Said {
  text: string
  failed: boolean
}

type Act = (call: () => Promise<unknown>, done: string, doing: Doing) => Promise<void>

/**
 * A part of the page. What its buttons did is said at its top, which gets the focus,
 * since the row that held the button is often gone.
 */
function Section({
  id,
  title,
  show = true,
  changed,
  children,
}: {
  id: string
  title: string
  /** Whether there is anything to show. After an action the section stays anyway. */
  show?: boolean
  changed: () => Promise<unknown>
  children: (act: Act) => ReactNode
}) {
  const [said, setSaid] = useState<Said | null>(null)
  const message = useRef<HTMLParagraphElement>(null)

  useEffect(() => {
    if (said) message.current?.focus()
  }, [said])

  const act: Act = async (call, done, doing) => {
    setSaid(null)
    let result: Said
    try {
      await call()
      result = { text: done, failed: false }
    } catch (error) {
      result = { text: socialMessage(error, doing), failed: true }
    }
    await changed()
    setSaid(result)
  }

  if (!show && !said) return null
  return (
    <section className="panel" aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`}>{title}</h2>
      {said && (
        <p
          ref={message}
          tabIndex={-1}
          role={said.failed ? 'alert' : 'status'}
          className={said.failed ? 'form-error' : 'status'}
        >
          {said.text}
        </p>
      )}
      {children(act)}
    </section>
  )
}

/** Whether the invite a notification led to has ended since it was sent. */
function useInviteOver(): boolean {
  const [params] = useSearchParams()
  const wanted = params.get('invite')
  const { refresh } = useSocial()
  const [over, setOver] = useState<string | null>(null)

  useEffect(() => {
    if (!wanted) return
    const abort = new AbortController()
    // Asked here, not read from the poll: what that has may be from before the invite.
    api('getSocial', { signal: abort.signal }).then(
      ({ invites }) => {
        if (!invites.some((invite) => invite.invite_id === wanted)) setOver(wanted)
        void refresh()
      },
      // The page says itself that it cannot be loaded.
      () => {},
    )
    return () => abort.abort()
  }, [wanted, refresh])

  return wanted !== null && over === wanted
}

function Friends() {
  const { data, error, refresh } = useSocial()
  const inviteOver = useInviteOver()
  const blocked = useLoad('blocks', (signal) => api('listBlocked', { signal }))

  // What the poll has may be up to a while old: ask now.
  useEffect(() => {
    void refresh()
  }, [refresh])

  const changed = async () => {
    blocked.reload()
    await refresh()
  }

  if (!data) {
    return error ? (
      <LoadFailed message={socialMessage(error, 'other')} onRetry={() => void refresh()} />
    ) : (
      <p role="status">Loading your friends.</p>
    )
  }

  return (
    <>
      {error !== null && (
        <p className="hint" role="status">
          This list may be out of date. {socialMessage(error, 'other')}
        </p>
      )}
      {inviteOver && (
        <p className="notice" role="status">
          That invite is over. Your friend can send you a new one.
        </p>
      )}
      <Invites />
      <Incoming requests={data.incoming} changed={changed} />
      <FriendList friends={data.friends} changed={changed} />
      <AddFriend changed={changed} />
      <InviteLink />
      <Outgoing requests={data.outgoing} changed={changed} />
      <Section
        id="blocked"
        title="Blocked players"
        show={(blocked.data?.items.length ?? 0) > 0 || blocked.error !== null}
        changed={changed}
      >
        {(act) =>
          blocked.data ? (
            blocked.data.items.length === 0 ? (
              <p>You have not blocked anybody.</p>
            ) : (
              <ul className="people">
                {blocked.data.items.map((player) => (
                  <li key={player.public_id}>
                    <PlayerName player={player} />
                    <div className="row-actions">
                      <Confirm
                        label="Unblock"
                        name={player.display_name}
                        question={`Unblock ${player.display_name}? They can send you requests again.`}
                        yes="Yes, unblock"
                        onYes={() =>
                          act(
                            () =>
                              api('unblockPlayer', { params: { public_id: player.public_id } }),
                            `${player.display_name} is no longer blocked.`,
                            'unblock',
                          )
                        }
                      />
                    </div>
                  </li>
                ))}
              </ul>
            )
          ) : (
            <LoadFailed message={socialMessage(blocked.error, 'other')} onRetry={blocked.reload} />
          )
        }
      </Section>
    </>
  )
}

/** All of them, also those put aside in the notice: joining may not have worked at once. */
function Invites() {
  const { data } = useSocial()
  const { join, dismiss, busy, failure } = useInviteActions()
  const invites = data?.invites ?? []
  if (invites.length === 0 && !failure) return null
  return (
    <section className="panel" aria-labelledby="invites-title">
      <h2 id="invites-title">Invitations</h2>
      <p className="form-error" role="alert">
        {failure}
      </p>
      <ul className="people">
        {invites.map((invite) => (
          <li key={invite.invite_id}>
            <p className="player-name">{inviteText(invite)}</p>
            <div className="row-actions">
              <button
                type="button"
                className="button-primary"
                aria-disabled={busy || undefined}
                aria-label={`Join ${invite.player.display_name}`}
                onClick={() => void join(invite)}
              >
                Join
              </button>
              <button
                type="button"
                aria-disabled={busy || undefined}
                aria-label={`Not now, ${invite.player.display_name}`}
                onClick={() => void dismiss(invite)}
              >
                Not now
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

function BlockButton({ player, act }: { player: PlayerCard; act: Act }) {
  return (
    <Confirm
      label="Block"
      name={player.display_name}
      question={`Block ${player.display_name}? You stop being friends and will not get their requests or invitations.`}
      yes="Yes, block"
      onYes={() =>
        act(
          () => api('blockPlayer', { params: { public_id: player.public_id } }),
          `${player.display_name} is blocked.`,
          'block',
        )
      }
    />
  )
}

function Incoming({
  requests,
  changed,
}: {
  requests: FriendRequest[]
  changed: () => Promise<unknown>
}) {
  return (
    <Section id="incoming" title="Requests for you" show={requests.length > 0} changed={changed}>
      {(act) => (
        <ul className="people">
          {requests.map(({ player }) => (
            <li key={player.public_id}>
              <PlayerName player={player} />
              <div className="row-actions">
                <button
                  type="button"
                  className="button-primary"
                  aria-label={`Accept ${player.display_name}`}
                  onClick={() =>
                    void act(
                      () =>
                        api('acceptFriendRequest', { params: { public_id: player.public_id } }),
                      `You and ${player.display_name} are now friends.`,
                      'request',
                    )
                  }
                >
                  Accept
                </button>
                <button
                  type="button"
                  aria-label={`Decline ${player.display_name}`}
                  onClick={() =>
                    void act(
                      () =>
                        api('declineFriendRequest', { params: { public_id: player.public_id } }),
                      'The request is removed.',
                      'request',
                    )
                  }
                >
                  Decline
                </button>
                <BlockButton player={player} act={act} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </Section>
  )
}

function FriendList({
  friends,
  changed,
}: {
  friends: Friend[]
  changed: () => Promise<unknown>
}) {
  return (
    <Section id="friends" title="Your friends" changed={changed}>
      {(act) =>
        friends.length === 0 ? (
          <p>No friends yet. Add one by username, or send your invite link.</p>
        ) : (
          <ul className="people">
            {sortFriends(friends).map(({ player, status }) => (
              <li key={player.public_id}>
                <PlayerName player={player} />
                <p className={status.state === 'offline' ? 'presence presence-off' : 'presence'}>
                  {statusText(status)}
                </p>
                <div className="row-actions">
                  <Confirm
                    label="Remove"
                    name={player.display_name}
                    question={`Remove ${player.display_name} from your friends?`}
                    yes="Yes, remove"
                    onYes={() =>
                      act(
                        () => api('removeFriend', { params: { public_id: player.public_id } }),
                        `${player.display_name} is removed from your friends.`,
                        'friend',
                      )
                    }
                  />
                  <BlockButton player={player} act={act} />
                </div>
              </li>
            ))}
          </ul>
        )
      }
    </Section>
  )
}

function AddFriend({ changed }: { changed: () => Promise<unknown> }) {
  const [done, setDone] = useState('')
  const form = useForm({
    initial: { username: '' },
    check: ({ username }) => ({ username: checkUsername(username.trim()) }),
    async send({ username }) {
      setDone('')
      try {
        const { state, player } = await api('sendFriendRequest', {
          body: { username: username.trim() },
        })
        form.reset()
        setDone(
          state === 'friends'
            ? `You and ${player.display_name} are now friends.`
            : `Request sent to ${player.display_name}. It waits until they answer.`,
        )
        await changed()
      } catch (error) {
        // These are about what was typed; the rest is shown under the form by the form.
        if (
          error instanceof ApiError &&
          ['not_found', 'own_account', 'blocked_by_you', 'limit_reached', 'forbidden'].includes(
            error.code,
          )
        ) {
          throw new Explained(socialMessage(error, 'add'))
        }
        throw error
      }
    },
    fieldError: (error) => (error instanceof Explained ? { username: error.message } : null),
  })
  const field = form.field('username')

  return (
    <section className="panel" aria-labelledby="add-title">
      <h2 id="add-title">Add a friend</h2>
      <form className="form" {...form.props}>
        <Field
          label="Their username"
          autoComplete="off"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          {...field}
          onChange={(value) => {
            setDone('')
            field.onChange(value)
          }}
        />
        <p className="status" role="status">
          {done}
        </p>
        <Submit busy={form.busy} failure={form.failure} busyText="Sending…">
          Send request
        </Submit>
      </form>
    </section>
  )
}

/** A failure that already has its own words. */
class Explained extends ApiError {
  constructor(message: string) {
    super('not_found', message)
  }
}

const inviteUrl = (code: string) => `${window.location.origin}/friends/add/${code}`

function InviteLink() {
  const loaded = useLoad('settings', (signal) => api('getSocialSettings', { signal }))
  /** What a change answered, which is newer than what was loaded. */
  const [settings, setSettings] = useState<SocialSettings | null>(null)
  const current = settings ?? loaded.data

  if (!current) {
    return (
      <section className="panel" aria-labelledby="link-title">
        <h2 id="link-title">Your invite link</h2>
        {loaded.error ? (
          <LoadFailed message={socialMessage(loaded.error, 'other')} onRetry={loaded.reload} />
        ) : (
          <p role="status">Loading…</p>
        )}
      </section>
    )
  }
  return (
    <>
      <YourLink settings={current} onChange={setSettings} />
      <Privacy settings={current} onChange={setSettings} />
    </>
  )
}

interface SettingsProps {
  settings: SocialSettings
  onChange: (settings: SocialSettings) => void
}

function YourLink({ settings, onChange }: SettingsProps) {
  const [said, setSaid] = useState<Said | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const url = inviteUrl(settings.invite_code)

  async function copy() {
    try {
      await navigator.clipboard.writeText(url)
      setSaid({ text: 'Link copied.', failed: false })
    } catch {
      // No clipboard, or not allowed: the person can copy the marked text.
      input.current?.select()
      setSaid({ text: 'Copy the marked link yourself.', failed: false })
    }
  }

  async function share() {
    try {
      await navigator.share({ title: 'Sudoku4Two', text: 'Add me on Sudoku4Two', url })
    } catch {
      // Closing the share sheet is not a failure.
    }
  }

  async function renew() {
    setSaid(null)
    try {
      onChange(await api('renewInviteCode'))
      setSaid({ text: 'This is your new link. The old one no longer works.', failed: false })
    } catch (error) {
      setSaid({ text: socialMessage(error, 'other'), failed: true })
    }
  }

  return (
    <section className="panel" aria-labelledby="link-title">
      <h2 id="link-title">Your invite link</h2>
      <p className="hint">Send it to a friend. Opening it lets them ask to be your friend.</p>
      <div className="field">
        <label htmlFor="invite-link">Invite link</label>
        <div className="field-line">
          <input
            id="invite-link"
            ref={input}
            readOnly
            value={url}
            onFocus={(event) => event.target.select()}
          />
        </div>
      </div>
      <div className="row-actions">
        <button type="button" className="button-primary" onClick={() => void copy()}>
          Copy link
        </button>
        {typeof navigator.share === 'function' && (
          <button type="button" onClick={() => void share()}>
            Share
          </button>
        )}
        <Confirm
          label="Make a new link"
          question="Make a new link? The old one stops working."
          yes="Yes, make a new link"
          onYes={renew}
        />
      </div>
      <p
        className={said?.failed ? 'form-error' : 'status'}
        role={said?.failed ? 'alert' : 'status'}
      >
        {said?.text}
      </p>
    </section>
  )
}

function Privacy({ settings, onChange }: SettingsProps) {
  const [said, setSaid] = useState<Said | null>(null)
  const [wanted, setWanted] = useState<boolean | null>(null)
  const busy = useRef(false)

  async function hide(status_hidden: boolean) {
    if (busy.current) return
    busy.current = true
    setWanted(status_hidden)
    setSaid(null)
    try {
      onChange(await api('changeSocialSettings', { body: { status_hidden } }))
      setSaid({
        text: status_hidden ? 'Friends now see you as offline.' : 'Friends can see your status.',
        failed: false,
      })
    } catch (error) {
      setSaid({ text: socialMessage(error, 'other'), failed: true })
    } finally {
      busy.current = false
      setWanted(null)
    }
  }

  return (
    <section className="panel" aria-labelledby="privacy-title">
      <h2 id="privacy-title">Privacy</h2>
      <label className="check">
        <input
          type="checkbox"
          checked={wanted ?? settings.status_hidden}
          onChange={(event) => void hide(event.target.checked)}
        />
        <span>Hide my status from friends</span>
      </label>
      <p className="hint">You then look offline to them. The leaderboard stays as it is.</p>
      <p
        className={said?.failed ? 'form-error' : 'status'}
        role={said?.failed ? 'alert' : 'status'}
      >
        {said?.text}
      </p>
    </section>
  )
}

function Outgoing({
  requests,
  changed,
}: {
  requests: FriendRequest[]
  changed: () => Promise<unknown>
}) {
  return (
    <Section id="outgoing" title="Requests you sent" show={requests.length > 0} changed={changed}>
      {(act) => (
        <ul className="people">
          {requests.map(({ player }) => (
            <li key={player.public_id}>
              <PlayerName player={player} />
              <p className="presence presence-off">Waiting for an answer</p>
              <div className="row-actions">
                <button
                  type="button"
                  aria-label={`Cancel the request to ${player.display_name}`}
                  onClick={() =>
                    void act(
                      () =>
                        api('cancelFriendRequest', { params: { public_id: player.public_id } }),
                      'The request is cancelled.',
                      'request',
                    )
                  }
                >
                  Cancel request
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Section>
  )
}
