import { useShowMistakes } from './settings'
import './counter.css'

/** The choice for the next level started. It cannot be changed during one. */
export function ShowMistakesToggle({ hints = true }: { hints?: boolean }) {
  const [show, setShow] = useShowMistakes()
  return (
    <div className="mistake-setting">
      <label className="toggle">
        <input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} />
        Show mistakes
      </label>
      <p className="hint">
        {show
          ? `Wrong digits are marked. The third mistake ends the attempt.${hints ? ' Hints are available.' : ''}`
          : `Wrong digits are not marked${hints ? ', there is no limit, and there are no hints.' : ' and there is no limit.'}`}
      </p>
    </div>
  )
}
