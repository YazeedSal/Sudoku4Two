import { useEffect, useRef, useState } from 'react'
import { focusOnShow } from '../pages/focusOnShow'

/** A button for something that should not happen by accident: it asks first. */
export function Confirm({
  label,
  name,
  question,
  yes,
  onYes,
}: {
  label: string
  /** Whom it is about, for those who cannot see which row the button is in. */
  name?: string
  question: string
  yes: string
  onYes: () => Promise<unknown>
}) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const asked = useRef(false)
  const running = useRef(false)
  const opener = useRef<HTMLButtonElement>(null)

  // Cancelling puts the focus back where it was.
  useEffect(() => {
    if (!open && asked.current) opener.current?.focus()
  }, [open])

  async function confirm() {
    if (running.current) return
    running.current = true
    setBusy(true)
    try {
      await onYes()
      asked.current = false
      setOpen(false)
    } finally {
      running.current = false
      setBusy(false)
    }
  }

  if (!open) {
    return (
      <button
        type="button"
        ref={opener}
        aria-label={name ? `${label} ${name}` : undefined}
        onClick={() => {
          asked.current = true
          setOpen(true)
        }}
      >
        {label}
      </button>
    )
  }
  return (
    <div className="ask" role="group" aria-label={question}>
      <p tabIndex={-1} ref={focusOnShow}>
        {question}
      </p>
      <button
        type="button"
        className="button-danger"
        aria-disabled={busy || undefined}
        onClick={() => void confirm()}
      >
        {yes}
      </button>
      <button type="button" onClick={() => setOpen(false)}>
        Cancel
      </button>
    </div>
  )
}
