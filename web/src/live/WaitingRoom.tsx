import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Bubble, ReactButton, ReactionPicker } from './Reactions'
import { DIFFICULTY_NAMES } from '../game/format'
import { Page } from '../layout/Page'
import { inviteLink } from './code'
import { InviteFriend } from './InviteFriend'
import type { LiveGame, Player, Snapshot } from './game'
import { MODE_NAMES, playerNamed } from './names'
import { useNow } from './useNow'

interface Props {
  game: LiveGame
  snapshot: Snapshot
}

function Invite({ code }: { code: string }) {
  const [said, setSaid] = useState('')
  const link = inviteLink(code)
  const canShare = typeof navigator.share === 'function'

  async function copy() {
    try {
      await navigator.clipboard.writeText(link)
      setSaid('Link copied.')
    } catch {
      setSaid('Copying did not work. Select the link and copy it.')
    }
  }

  return (
    <section className="invite" aria-label="Invite a friend">
      <p className="hint">Room code</p>
      <p className="room-code">{code}</p>
      <p className="invite-link">{link}</p>
      <div className="invite-actions">
        <button type="button" onClick={() => void copy()}>
          Copy link
        </button>
        {canShare && (
          <button
            type="button"
            // Closing the share sheet is not an error worth mentioning.
            onClick={() =>
              void navigator.share({ title: 'Sudoku4Two', url: link }).catch(() => {})
            }
          >
            Share
          </button>
        )}
      </div>
      <p role="status" className="status">
        {said}
      </p>
    </section>
  )
}

function Seat({
  player,
  you,
  children,
}: {
  player: Player | undefined
  you: boolean
  children?: ReactNode
}) {
  if (!player) {
    return (
      <li className="seat seat-empty">
        <span className="seat-name">Waiting for a friend</span>
      </li>
    )
  }
  return (
    <li className={you ? 'seat' : 'seat seat-other'}>
      <span className="seat-name">
        {player.display_name}
        {you && ' (you)'}
      </span>
      <span className="seat-state">
        {!player.connected ? 'Disconnected' : player.ready ? '✓ Ready' : 'Not ready'}
      </span>
      {children}
    </li>
  )
}

export function WaitingRoom({ game, snapshot }: Props) {
  const info = snapshot.info!
  const counting = snapshot.status === 'countdown' && snapshot.startsAt !== null
  const quick = info.quick
  const now = useNow(counting || quick, 100)
  const readyIn =
    quick && !counting && snapshot.readyBy !== null
      ? Math.max(0, Math.ceil((snapshot.readyBy - now) / 1000))
      : null
  const [picking, setPicking] = useState(false)
  const reactButton = useRef<HTMLButtonElement>(null)
  const closePicker = useCallback((refocus: boolean) => {
    setPicking(false)
    if (refocus) reactButton.current?.focus({ preventScroll: true })
  }, [])
  const seconds = counting ? Math.max(0, Math.ceil((snapshot.startsAt! - now) / 1000)) : 0
  const mine = playerNamed(snapshot, true)
  const other = playerNamed(snapshot, false)
  const offline = snapshot.link !== 'open'
  const ready = useRef<HTMLButtonElement>(null)

  useEffect(() => ready.current?.focus({ preventScroll: true }), [counting])

  return (
    <div className="waiting">
      <Page
        title={`${MODE_NAMES[info.mode]}, ${DIFFICULTY_NAMES[info.difficulty].toLowerCase()}`}
      >
        {counting ? (
          <div className="countdown" role="timer" aria-label="Starts in">
            <span key={seconds}>{seconds || 'Go'}</span>
          </div>
        ) : quick ? (
          <section className="invite" aria-label="Quick match">
            <p>You were matched with another player.</p>
            {readyIn !== null && (
              <p className="ready-in">
                Press ready within{' '}
                <strong role="timer" aria-label="Seconds to be ready">
                  {readyIn}
                </strong>{' '}
                s
              </p>
            )}
          </section>
        ) : (
          <Invite code={info.joinCode} />
        )}
        <ul className="seats" aria-label="Players">
          <Seat player={mine} you />
          <Seat player={other} you={false}>
            <Bubble snapshot={snapshot} />
          </Seat>
        </ul>
        {!other && !quick && <InviteFriend gameId={game.gameId} />}
        <div className="waiting-actions">
          <button
            type="button"
            ref={ready}
            className={mine?.ready ? undefined : 'button-primary'}
            disabled={offline}
            onClick={() => game.setReady(!mine?.ready)}
          >
            {counting ? 'Stop the countdown' : mine?.ready ? 'Not ready after all' : 'I am ready'}
          </button>
          <button type="button" disabled={offline} onClick={() => game.leave()}>
            {quick ? 'Leave' : 'Leave room'}
          </button>
          {other && (
            <ReactButton
              snapshot={snapshot}
              open={picking}
              onClick={() => setPicking(!picking)}
              buttonRef={reactButton}
            />
          )}
        </div>
        {picking && other && (
          <ReactionPicker
            game={game}
            snapshot={snapshot}
            opener={reactButton}
            onClose={closePicker}
          />
        )}
        <p className="status">
          {offline
            ? 'Reconnecting.'
            : snapshot.event?.kind === 'no-puzzles'
              ? 'There are no puzzles for this room right now. Please try again later.'
              : mine?.ready && !counting
                ? other
                  ? `Waiting for ${other.display_name} to be ready.`
                  : quick
                    ? ''
                    : 'The game starts when your friend joins and is ready.'
                : ''}
        </p>
      </Page>
    </div>
  )
}
