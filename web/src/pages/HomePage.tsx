import { Link } from 'react-router'
import { Page } from '../layout/Page'

export function HomePage() {
  return (
    <div className="home">
      <Page title="Home" heading="Sudoku for one, or for two" documentTitle={null}>
        <div className="tiles" aria-hidden="true">
          <span className="tile-mine">5</span>
          <span />
          <span>3</span>
          <span />
          <span className="tile-chosen">4</span>
          <span />
          <span>8</span>
          <span />
          <span className="tile-theirs">2</span>
        </div>
        <p>Fill the grid so every row, column and box holds 1 to 9. No account needed.</p>
        <Link to="/practice" className="button-link">
          Play a practice puzzle
        </Link>
      </Page>
    </div>
  )
}
