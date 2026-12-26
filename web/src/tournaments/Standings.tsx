import { formatTime } from '../game/format'
import type { Standing, Standings as StandingsData } from '../contract/rest'
import { players } from './format'

function Row({ row }: { row: Standing }) {
  return (
    <tr className={row.you ? 'row-you' : undefined}>
      <td>{row.place ?? '-'}</td>
      <th scope="row">
        {row.display_name}
        {row.you && <span className="you-mark"> (you)</span>}
      </th>
      <td>{row.solved}</td>
      <td>{row.last_solve_ms === null ? '-' : formatTime(row.last_solve_ms)}</td>
    </tr>
  )
}

/** The server's ranking, with the own row in sight wherever it is. */
export function Standings({ standings }: { standings: StandingsData }) {
  const { top, you, review_notice } = standings
  const below = you && !top.some((row) => row.you) ? you : null
  return (
    <>
      {review_notice && (
        <p className="notice" role="status">
          {review_notice}
        </p>
      )}
      {you && (
        <p className="own-summary">
          {you.place === null
            ? `You solved ${you.solved}. Your result is not ranked.`
            : `You are ${you.place} of ${players(standings.participant_count)}, with ${you.solved} solved.`}
        </p>
      )}
      {top.length === 0 && !below ? (
        <p>No results yet.</p>
      ) : (
        <table className="standings">
          <caption className="visually-hidden">Standings</caption>
          <thead>
            <tr>
              <th scope="col">Place</th>
              <th scope="col">Player</th>
              <th scope="col">Solved</th>
              <th scope="col">Last solve</th>
            </tr>
          </thead>
          <tbody>
            {top.map((row, i) => (
              <Row key={i} row={row} />
            ))}
            {below && (
              <>
                <tr aria-hidden="true" className="row-gap">
                  <td colSpan={4}>…</td>
                </tr>
                <Row row={below} />
              </>
            )}
          </tbody>
        </table>
      )}
    </>
  )
}
