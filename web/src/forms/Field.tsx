import { useId, useState, type InputHTMLAttributes, type ReactNode } from 'react'
import './forms.css'

interface Props
  extends Omit<InputHTMLAttributes<HTMLInputElement>, 'onChange' | 'value' | 'name'> {
  label: string
  name: string
  value: string
  onChange: (value: string) => void
  error?: string
  hint?: string
  /** A button inside the line of the input. */
  after?: ReactNode
}

export function Field({ label, error, hint, after, onChange, ...input }: Props) {
  const id = useId()
  const hintId = hint ? `${id}-hint` : undefined
  const errorId = `${id}-error`
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="field-line">
        <input
          {...input}
          id={id}
          aria-invalid={error ? true : undefined}
          aria-describedby={[error && errorId, hintId].filter(Boolean).join(' ') || undefined}
          onChange={(event) => onChange(event.target.value)}
        />
        {after}
      </div>
      {hint && (
        <p className="hint" id={hintId}>
          {hint}
        </p>
      )}
      <p className="field-error" id={errorId} aria-live="polite">
        {error}
      </p>
    </div>
  )
}

export function PasswordField(props: Omit<Props, 'type' | 'after'>) {
  const [shown, setShown] = useState(false)
  return (
    <Field
      {...props}
      type={shown ? 'text' : 'password'}
      autoCapitalize="none"
      autoCorrect="off"
      spellCheck={false}
      after={
        <button
          type="button"
          className="reveal"
          aria-pressed={shown}
          aria-label={`Show ${props.label.toLowerCase()}`}
          onClick={() => setShown(!shown)}
        >
          {shown ? 'Hide' : 'Show'}
        </button>
      }
    />
  )
}

/** The button that sends a form, and what went wrong with the form as a whole. */
export function Submit({
  busy,
  failure,
  busyText,
  disabled = false,
  danger = false,
  children,
}: {
  busy: boolean
  failure: string
  busyText: string
  disabled?: boolean
  danger?: boolean
  children: ReactNode
}) {
  return (
    <>
      <p className="form-error" role="alert">
        {failure}
      </p>
      {/* Not `disabled` while busy: that would drop the focus. */}
      <button
        type="submit"
        className={danger ? 'button-danger' : 'button-primary'}
        aria-disabled={busy || undefined}
        disabled={disabled}
      >
        {busy ? busyText : children}
      </button>
    </>
  )
}
