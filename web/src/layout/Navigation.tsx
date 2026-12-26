import { useEffect, useId, useRef, useState } from 'react'
import { NavLink, useLocation } from 'react-router'
import { useSocial } from '../social/context'
import { NAVIGATION } from './navigation'

function Count({ count }: { count: number }) {
  if (count === 0) return null
  return (
    <span className="count" aria-hidden="true">
      {count}
    </span>
  )
}

/** The number is told in the name, where it is read as one thing. */
const named = (label: string, count: number) => (count > 0 ? `${label}, ${count} new` : undefined)

/**
 * A row of links on wide screens. On others a button opens them as a list, which lies over
 * the page and so takes no room from it.
 */
export function Navigation() {
  const { data, pending } = useSocial()
  const { key } = useLocation()
  /** The page the menu was opened on: going anywhere closes it. */
  const [openOn, setOpenOn] = useState<string | null>(null)
  const open = openOn === key
  const nav = useRef<HTMLElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const id = useId()
  const waiting = (data?.incoming.length ?? 0) + pending.length

  useEffect(() => {
    if (!open) return
    const outside = (event: Event) => {
      if (!nav.current?.contains(event.target as Node)) setOpenOn(null)
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [open])

  return (
    <nav
      aria-label="Main"
      ref={nav}
      onKeyDown={(event) => {
        if (event.key !== 'Escape' || !open) return
        setOpenOn(null)
        button.current?.focus()
      }}
      // Tabbing out of the list closes it. A click elsewhere is seen above.
      onBlur={(event) => {
        const next = event.relatedTarget
        if (next && !event.currentTarget.contains(next)) setOpenOn(null)
      }}
    >
      <button
        type="button"
        className="menu-button"
        ref={button}
        aria-label={named('Menu', waiting)}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpenOn(open ? null : key)}
      >
        Menu
        <Count count={waiting} />
      </button>
      <div id={id} className={open ? 'menu menu-open' : 'menu'}>
        {NAVIGATION.map((entry) => (
          <NavLink
            key={entry.to}
            to={entry.to}
            aria-label={entry.count === 'social' ? named(entry.label, waiting) : undefined}
          >
            {entry.label}
            {entry.count === 'social' && <Count count={waiting} />}
          </NavLink>
        ))}
      </div>
    </nav>
  )
}
