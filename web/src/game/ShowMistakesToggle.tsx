import { useShowMistakes } from './settings'
import './counter.css'

/** The choice for the next level started. It cannot be changed during one. */
export function ShowMistakesToggle() {
  const [show, setShow] = useShowMistakes()
  return (
    <div className="mistake-setting">
      <label className="toggle">
        <input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} />
        Show mistakes
      </label>
      <p className="hint">
        {show
          ? 'Wrong digits are marked. The third mistake ends the attempt.'
          : 'Wrong digits are not marked, and there is no limit.'}
      </p>
    </div>
  )
}
