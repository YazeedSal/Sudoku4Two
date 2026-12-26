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
  over = false,
  opener,
  onClose,
}: {
  game: LiveGame
  snapshot: Snapshot
  /** The cell that look_here points at. */
  selected?: CellIndex | null
  /** Lies over the lines above the board, so that board and keys stay in view. */
  over?: boolean
  /** The button that opens and closes it. */
  opener: React.RefObject<HTMLButtonElement | null>
  onClose: (refocus: boolean) => void
}) {
  const on = useReactionsOn()
  const box = useRef<HTMLDivElement>(null)
  const first = useRef<HTMLButtonElement>(null)
  const [nudged, setNudged] = useState(false)
  const name = otherName(snapshot)
  const coop = snapshot.info?.mode === 'coop' && snapshot.status === 'active'
  const alone = !snapshot.players.some((p) => p.player_id !== snapshot.info?.you && p.connected)
  const wait = snapshot.reactWait || snapshot.link !== 'open' || alone

  useEffect(() => first.current?.focus({ preventScroll: true }), [on])

  // Going back to the game closes it. The board does not: a cell is chosen there to point at.
  useEffect(() => {
    function outside(event: Event) {
      const target = event.target as Element
      if (box.current?.contains(target) || opener.current?.contains(target)) return
      if (!target.closest?.('.board')) onClose(false)
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [onClose, opener])

  let hint = ''
  if (!on) hint = ''
  else if (alone) hint = 'Nobody else is here.'
  else if (snapshot.reactWait) hint = 'Wait a moment.'
  else if (nudged && selected === null) hint = 'Choose a cell first.'

  return (
    <div
      className={over ? 'reactions reactions-over' : 'reactions'}
      role="group"
      aria-label="Reactions"
      ref={box}
      onKeyDown={(event) => {
        if (event.key === 'Escape') onClose(true)
      }}
    >
      {!on && <p className="reactions-off">Reactions are off.</p>}
      {on &&
        ORDER.filter((id) => coop || id !== 'look_here').map((id, index) => {
          const pointless = id === 'look_here' && selected === null
          return (
            <button
              type="button"
              key={id}
              ref={index === 0 ? first : undefined}
              // Not `disabled`: that would throw the focus away while waiting.
              aria-disabled={wait || pointless || undefined}
              onClick={() => {
                if (pointless) setNudged(true)
                else if (game.react(id, id === 'look_here' ? selected : null)) onClose(true)
              }}
            >
              <Drawing path={REACTION_PATHS[id]} />
              <span>{REACTION_NAMES[id]}</span>
            </button>
          )
        })}
      {on ? (
        <>
          <button
            type="button"
            className="reaction-option"
            aria-label={snapshot.muted ? `Unmute ${name}` : `Mute ${name}`}
            onClick={() => game.setMuted(!snapshot.muted)}
          >
            {snapshot.muted ? 'Unmute' : 'Mute'}
          </button>
          <button
            type="button"
            className="reaction-option"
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
        <button
          type="button"
          className="reaction-option"
          ref={first}
          onClick={() => setReactionsOn(true)}
        >
          Turn reactions on
        </button>
      )}
      <button type="button" className="reaction-option" onClick={() => onClose(true)}>
        Close
      </button>
      {/* Over the choice, so that it takes no room. */}
      <p role="status" className="reaction-hint">
        {hint}
      </p>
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
