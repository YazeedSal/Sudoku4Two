/** Sending a reaction, and showing and saying the other's. */
import { useEffect, useRef, useState } from 'react'
import type { CellIndex } from '../contract/rest'
import type { LiveGame, Snapshot } from './game'
import { otherName } from './names'
import {
  BUBBLE_PATH,
  REACTION_NAMES,
  REACTION_PATHS,
  reactionText,
  setReactionsOn,
  useReactionsOn,
  type ReactionId,
} from './reactions'

/** A screen reader is told of at most one reaction in this time. */
export const SAY_GAP_MS = 4_000
const SAY_CLEAR_MS = 3_000

function Drawing({ path }: { path: string }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={path} />
    </svg>
  )
}

/** Opens and closes the choice. Shows for a moment what was just sent. */
export function ReactButton({
  snapshot,
  open,
  onClick,
  buttonRef,
}: {
  snapshot: Snapshot
  open: boolean
  onClick: () => void
  buttonRef: React.Ref<HTMLButtonElement>
}) {
  const { sentReaction } = snapshot
  return (
    <button
      type="button"
      ref={buttonRef}
      className={sentReaction ? 'react-button react-sent' : 'react-button'}
      aria-expanded={open}
      onClick={onClick}
    >
      <Drawing path={sentReaction ? REACTION_PATHS[sentReaction] : BUBBLE_PATH} />
      <span className="react-label">React</span>
    </button>
  )
}

const ORDER = Object.keys(REACTION_NAMES) as ReactionId[]

export function ReactionPicker({
  game,
  snapshot,
  selected = null,
  onClose,
}: {
  game: LiveGame
  snapshot: Snapshot
  /** The cell that look_here points at. */
  selected?: CellIndex | null
  onClose: () => void
}) {
  const on = useReactionsOn()
  const first = useRef<HTMLButtonElement>(null)
  const name = otherName(snapshot)
  const coop = snapshot.info?.mode === 'coop' && snapshot.status === 'active'
  const alone = !snapshot.players.some((p) => p.player_id !== snapshot.info?.you && p.connected)
  const wait = snapshot.reactWait || snapshot.link !== 'open' || alone

  useEffect(() => first.current?.focus({ preventScroll: true }), [on])

  let hint = ''
  if (alone) hint = 'Nobody else is here right now.'
  else if (snapshot.reactWait) hint = 'Wait a moment before the next one.'
  else if (coop && selected === null) hint = 'Choose a cell first to point at it.'

  return (
    <div
      className="reactions"
      role="group"
      aria-label="Reactions"
      onKeyDown={(event) => {
        if (event.key === 'Escape') onClose()
      }}
    >
      {on ? (
        <div className="reaction-grid">
          {ORDER.filter((id) => coop || id !== 'look_here').map((id, index) => (
            <button
              type="button"
              key={id}
              ref={index === 0 ? first : undefined}
              // Not `disabled`: that would throw the focus away while waiting.
              aria-disabled={wait || (id === 'look_here' && selected === null) || undefined}
              onClick={() => {
                if (game.react(id, id === 'look_here' ? selected : null)) onClose()
              }}
            >
              <Drawing path={REACTION_PATHS[id]} />
              <span>{REACTION_NAMES[id]}</span>
            </button>
          ))}
        </div>
      ) : (
        <p>Reactions are off.</p>
      )}
      <p role="status" className="reaction-hint">
        {on ? hint : ''}
      </p>
      <div className="reaction-options">
        {on ? (
          <>
            <button
              type="button"
              aria-pressed={snapshot.muted}
              onClick={() => game.setMuted(!snapshot.muted)}
            >
              <span className="ellipsis">Mute {name}</span>
              {snapshot.muted && <span aria-hidden="true"> ✓</span>}
            </button>
            <button
              type="button"
              aria-label="Turn off reactions"
              onClick={() => {
                setReactionsOn(false)
                game.dismissReaction()
              }}
            >
              Turn off
            </button>
          </>
        ) : (
          <button type="button" ref={first} onClick={() => setReactionsOn(true)}>
            Turn reactions on
          </button>
        )}
        <button type="button" onClick={onClose}>
          Close
        </button>
      </div>
    </div>
  )
}

/** The other's reaction, over the line that has their name. It takes no room. */
export function Bubble({ snapshot }: { snapshot: Snapshot }) {
  const { reaction } = snapshot
  if (!reaction) return null
  return (
    // Read out by ReactionNews.
    <span className="bubble" key={reaction.id} aria-hidden="true">
      <Drawing path={REACTION_PATHS[reaction.reaction]} />
      <span>{REACTION_NAMES[reaction.reaction]}</span>
    </span>
  )
}

/** Says the other's reactions politely: the latest one, and not too often. */
export function ReactionNews({ snapshot }: { snapshot: Snapshot }) {
  const { reaction } = snapshot
  const name = otherName(snapshot)
  const [said, setSaid] = useState('')
  const last = useRef(-Infinity)
  const id = reaction?.id
  const text = reaction
    ? `${name}: ${reactionText(reaction.reaction, reaction.cell)}.`
    : null
  // What is to be said when the wait is over: the latest one.
  const latest = useRef('')
  useEffect(() => {
    if (text) latest.current = text
  }, [text])

  // One timer at a time, which outlives the reaction: it must be said even if gone by then.
  const pending = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => {
    if (id === undefined || pending.current !== undefined) return
    pending.current = setTimeout(
      () => {
        pending.current = undefined
        last.current = Date.now()
        setSaid(latest.current)
      },
      Math.max(0, last.current + SAY_GAP_MS - Date.now()),
    )
  }, [id])
  useEffect(
    () => () => {
      clearTimeout(pending.current)
      pending.current = undefined
    },
    [],
  )

  // Emptied again, so that the same words are read a second time.
  useEffect(() => {
    if (!said) return
    const timer = setTimeout(() => setSaid(''), SAY_CLEAR_MS)
    return () => clearTimeout(timer)
  }, [said])

  return (
    <p className="visually-hidden" role="status" aria-label="Reactions from the other player">
      {said}
    </p>
  )
}
