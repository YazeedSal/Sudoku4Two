import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'
import { friendlyMessage } from '../api/messages'
import type { NotificationSettings, PushState } from '../contract/rest'
import * as device from './device'
import './push.css'

interface Loaded {
  server: PushState
  settings: NotificationSettings | null
  /** This browser's address, if the account is reached there. */
  here: string | null
}

async function load(): Promise<Loaded> {
  const server = await api('getPushState')
  if (!server.available) return { server, settings: null, here: null }
  const settings = await api('getNotificationSettings')
  const usable = device.support() === 'ready' && Notification.permission === 'granted'
  const address = usable ? (await device.current().catch(() => null))?.endpoint : undefined
  const known = server.subscriptions.some((s) => s.endpoint === address)
  return { server, settings, here: known ? address! : null }
}

const HELP: Record<Exclude<device.Support, 'ready'>, string> = {
  blocked:
    'Your browser blocks notifications from this site. To allow them, open the site settings ' +
    '(the icon next to the address), set Notifications to Allow, then reload this page.',
  unsupported: 'This browser cannot show notifications.',
  'install-first':
    'On iPhone and iPad, notifications work only after you add this site to your home screen. ' +
    'Press Share, then Add to Home Screen, and open the site from there.',
}

function failureText(error: unknown): string {
  if (error instanceof ApiError) return friendlyMessage(error)
  if (error instanceof device.NotReady) {
    return 'Notifications are not ready yet. Reload the page and try again.'
  }
  return 'Your browser could not turn notifications on. Please try again later.'
}

export function NotificationsPanel() {
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [support, setSupport] = useState(device.support)
  const [failure, setFailure] = useState('')
  const [said, setSaid] = useState('')
  const [busy, setBusy] = useState(false)
  const running = useRef(false)

  const reload = useCallback(
    () =>
      load().then(
        (next) => {
          setLoaded(next)
          setFailure('')
        },
        (error: unknown) => setFailure(friendlyMessage(error)),
      ),
    [],
  )
  useEffect(() => void reload(), [reload])

  async function run(action: () => Promise<string>) {
    if (running.current) return
    running.current = true
    setBusy(true)
    setFailure('')
    setSaid('')
    try {
      setSaid(await action())
    } catch (error) {
      setFailure(failureText(error))
    }
    running.current = false
    setBusy(false)
  }

  async function turnOn(publicKey: string) {
    // Asked first, while the browser still counts this as the person's press.
    const answer = await Notification.requestPermission()
    if (answer !== 'granted') {
      setSupport(device.support())
      return answer === 'denied' ? '' : 'You did not allow notifications, so they stay off.'
    }
    const subscription = await device.subscribe(publicKey)
    const { keys } = subscription.toJSON()
    await api('addPushSubscription', {
      body: {
        endpoint: subscription.endpoint,
        keys: { p256dh: keys!.p256dh, auth: keys!.auth },
        replaces: null,
      },
    })
    await reload()
    return 'Notifications are on for this device.'
  }

  async function turnOff(endpoint: string) {
    await api('removePushSubscription', { body: { endpoint } })
    // The server has forgotten it: if the browser cannot, nothing is sent all the same.
    await device
      .current()
      .then((subscription) => subscription?.unsubscribe())
      .catch(() => {})
    await reload()
    return 'Notifications are off for this device.'
  }

  async function choose(change: Partial<NotificationSettings>) {
    const settings = await api('changeNotificationSettings', {
      body: { ...loaded!.settings!, ...change },
    })
    setLoaded((before) => before && { ...before, settings })
    return 'Saved.'
  }

  // Nothing while it is not known whether the server offers this, or when it does not.
  if (loaded ? !loaded.server.available : !failure) return null

  return (
    <section className="panel notifications" aria-labelledby="notifications-title">
      <h2 id="notifications-title">Notifications</h2>
      {loaded && (
        <>
          <p>Hear about game invites and your tournaments, also when this site is closed.</p>
          {support !== 'ready' ? (
            <p className="notice">{HELP[support]}</p>
          ) : loaded.here ? (
            <>
              <p>
                <strong>On for this device.</strong>
              </p>
              <button
                type="button"
                aria-disabled={busy || undefined}
                onClick={() => void run(() => turnOff(loaded.here!))}
              >
                Turn off for this device
              </button>
            </>
          ) : (
            <button
              type="button"
              className="button-primary"
              aria-disabled={busy || undefined}
              onClick={() => void run(() => turnOn(loaded.server.public_key!))}
            >
              Turn on for this device
            </button>
          )}
          {loaded.server.subscriptions.length > 0 && loaded.settings && (
            <fieldset>
              <legend>Tell me about (on all my devices)</legend>
              <label>
                <input
                  type="checkbox"
                  checked={loaded.settings.invites}
                  onChange={(e) => void run(() => choose({ invites: e.target.checked }))}
                />
                Game invites from friends
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={loaded.settings.tournaments}
                  onChange={(e) => void run(() => choose({ tournaments: e.target.checked }))}
                />
                Tournaments I joined, shortly before they start
              </label>
            </fieldset>
          )}
        </>
      )}
      <p className="status" role="status">
        {said}
      </p>
      <p className="form-error" role="alert">
        {failure}
      </p>
      {!loaded && (
        <button type="button" onClick={() => void reload()}>
          Try again
        </button>
      )}
    </section>
  )
}
