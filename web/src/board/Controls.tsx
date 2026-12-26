import type { ReactNode } from 'react'
import { DIGITS } from './cells'
import type { MoveInput } from './useMoveInput'
import './board.css'

interface Props {
  input: MoveInput
  /** How many of each digit are left, digit 1 first. */
  remaining: number[]
  disabled?: boolean
  /** Only where hints exist: a solo level that shows mistakes. */
  onHint?: () => void
}

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      {children}
    </svg>
  )
}

export function Controls({ input, remaining, disabled = false, onHint }: Props) {
  return (
    <div className="controls">
      <div className="pad" role="group" aria-label={input.notesMode ? 'Note digits' : 'Digits'}>
        {DIGITS.map((digit) => {
          const left = remaining[digit - 1]
          return (
            <button
              type="button"
              key={digit}
              className={left === 0 ? 'key key-digit key-done' : 'key key-digit'}
              aria-label={`${input.notesMode ? 'Note' : 'Enter'} ${digit}, ${left} left`}
              disabled={disabled}
              onClick={() => input.enterDigit(digit)}
            >
              <span className="key-number">{digit}</span>
              <span className="key-left">{left}</span>
            </button>
          )
        })}
        <button type="button" className="key" disabled={disabled} onClick={input.erase}>
          <Icon>
            <path d="M9 5h11v14H9l-6-7z M11.5 9.5l5 5 M16.5 9.5l-5 5" />
          </Icon>
          <span className="key-name">Erase</span>
        </button>
      </div>
      <div className={onHint ? 'tools tools-hint' : 'tools'}>
        <button
          type="button"
          className="key key-notes"
          aria-pressed={input.notesMode}
          disabled={disabled}
          onClick={input.toggleNotes}
        >
          <Icon>
            <path d="M4 20l1-4L16 5l3 3L8 19z M13.5 7.5l3 3" />
          </Icon>
          <span className="key-name">Notes</span>
          <span className="key-state" aria-hidden="true">
            {input.notesMode ? 'on' : 'off'}
          </span>
        </button>
        <button type="button" className="key" disabled={!input.canUndo} onClick={input.undo}>
          <Icon>
            <path d="M9 5L4 10l5 5 M4 10h10a6 6 0 010 12h-2" />
          </Icon>
          <span className="key-name">Undo</span>
        </button>
        <button type="button" className="key" disabled={!input.canRedo} onClick={input.redo}>
          <Icon>
            <path d="M15 5l5 5-5 5 M20 10H10a6 6 0 000 12h2" />
          </Icon>
          <span className="key-name">Redo</span>
        </button>
        {onHint && (
          <button type="button" className="key key-hint" disabled={disabled} onClick={onHint}>
            <Icon>
              <path d="M9 18h6 M10 21h4 M12 3a6 6 0 00-3.5 10.9V15h7v-1.1A6 6 0 0012 3z" />
            </Icon>
            <span className="key-name">Hint</span>
          </button>
        )}
      </div>
    </div>
  )
}
