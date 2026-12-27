import { Link } from 'react-router'
import { DIFFICULTIES, DIFFICULTY_NAMES } from '../game/format'
import type { Difficulty } from '../contract/rest'
import { Page } from '../layout/Page'
import './levels.css'

const ABOUT: Record<Difficulty, string> = {
  easy: 'A gentle start.',
  medium: 'A little more to think about.',
  hard: 'Notes will help.',
  expert: 'For patient players.',
}

/** Shows no levels, so that looking around makes no guest. */
export function LevelsPage() {
  return (
    <div className="levels">
      <Page title="Levels" heading="Choose a difficulty">
        <ul className="difficulties">
          {DIFFICULTIES.map((difficulty, index) => (
            <li key={difficulty}>
              <Link to={`/levels/${difficulty}`} state={{ play: true }}>
                <span className="steps" aria-hidden="true">
                  {DIFFICULTIES.map((step, i) => (
                    <span key={step} className={i <= index ? 'step step-on' : 'step'} />
                  ))}
                </span>
                <strong>{DIFFICULTY_NAMES[difficulty]}</strong>
                <span>{ABOUT[difficulty]}</span>
              </Link>
            </li>
          ))}
        </ul>
        <p>
          <Link to="/practice" className="text-link">
            Practise without an account
          </Link>
        </p>
        <p>
          <Link to="/offline" className="text-link">
            Download levels to play offline
          </Link>
        </p>
      </Page>
    </div>
  )
}
