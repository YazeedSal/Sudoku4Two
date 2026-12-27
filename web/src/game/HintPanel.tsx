import { friendlyMessage } from '../api/messages'
import type { SoloHint } from '../contract/rest'
import { focusOnShow } from '../pages/focusOnShow'
import { isFull, type HintView } from './hintMarks'
import './hint.css'

interface Props {
  hint: SoloHint | null
  view: HintView
  onView: (view: HintView) => void
  pending: boolean
  error: unknown
  /** What hints cost is being shown, before the first of a game. */
  warning: boolean
  onAccept: () => void
  onClose: () => void
}

export function HintPanel({ hint, view, onView, pending, error, warning, ...actions }: Props) {
  const { onAccept, onClose } = actions
  const full = hint !== null && isFull(hint, view)
  const count = hint?.steps.length ?? 0
  const index = full ? view.step : 0
  const step = hint?.steps[index]
  const open = warning || pending || hint !== null || error !== null

  // The button that was pressed is gone, so the focus goes to what took its place.
  const close = (label = 'Close', focus = false) => (
    <button type="button" key={label} ref={focus ? focusOnShow : undefined} onClick={onClose}>
      {label}
    </button>
  )

  const title = warning ? 'Before your first hint' : (step?.name ?? 'Hint')

  return (
    <section className={open ? 'hint-panel' : 'hint-panel hint-closed'} aria-label="Hint">
      {open && (
        <div className="hint-head">
          {/* The name is in the announced text below. */}
          <p className="hint-title" aria-hidden="true">
            {title}
            {count > 1 && full && !warning && (
              <span className="hint-count">
                {index + 1}/{count}
              </span>
            )}
          </p>
          <div className="hint-actions">
            {warning ? (
              <>
                <button type="button" className="primary" ref={focusOnShow} onClick={onAccept}>
                  Show hint
                </button>
                {close('Not now')}
              </>
            ) : hint && !full ? (
              <>
                <button
                  type="button"
                  className="primary"
                  key="explain"
                  ref={focusOnShow}
                  onClick={() => onView({ full: true, step: 0 })}
                >
                  Explain
                </button>
                {close()}
              </>
            ) : (
              <>
                {count > 1 && (
                  <>
                    {/* Not `disabled`, which would throw the focus away at either end. */}
                    <button
                      type="button"
                      aria-disabled={index === 0}
                      onClick={() => onView({ full: true, step: Math.max(0, index - 1) })}
                    >
                      Back
                    </button>
                    <button
                      type="button"
                      key="next"
                      className="primary"
                      ref={focusOnShow}
                      aria-disabled={index === count - 1}
                      onClick={() => onView({ full: true, step: Math.min(count - 1, index + 1) })}
                    >
                      Next
                    </button>
                  </>
                )}
                {close('Close', step !== undefined && count === 1)}
              </>
            )}
          </div>
        </div>
      )}
      {/* Always there, so that what appears in it is announced. Scrolls if it must. */}
      <div className="hint-text" role="status" tabIndex={open ? 0 : undefined}>
        {warning ? (
          <p>
            With a hint, this game earns no bonus XP for speed or no mistakes, and sets no best
            time. Solving it still earns XP.
          </p>
        ) : error !== null ? (
          <p>{friendlyMessage(error)}</p>
        ) : step ? (
          <>
            <p className="visually-hidden">
              {step.name}
              {count > 1 && full && `, step ${index + 1} of ${count}`}.
            </p>
            {full ? (
              <p>
                {step.why} <strong>{step.action}</strong>
              </p>
            ) : (
              <p>
                {step.where}
                {count > 1 && ` It takes ${count} steps.`}
              </p>
            )}
          </>
        ) : pending ? (
          <p>Getting a hint.</p>
        ) : null}
      </div>
    </section>
  )
}
