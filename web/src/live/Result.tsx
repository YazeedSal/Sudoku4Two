import { Fragment } from 'react'
import { formatTime } from '../game/format'
import { XpReward } from '../game/XpReward'
import { focusOnShow } from '../pages/focusOnShow'
import type { LiveGame, Snapshot } from './game'
import { otherName, playerNamed } from './names'
import { headline } from './outcome'

interface Props {
  game: LiveGame
  snapshot: Snapshot
  onRematch: () => void
}

export function Result({ game, snapshot, onRematch }: Props) {
  const { info, results, rematch, elapsedMs } = snapshot
  const race = info?.mode === 'race'
  const name = otherName(snapshot)
  const other = playerNamed(snapshot, false)
  const mine = results?.find((result) => result.player_id === info?.you)
  const rows = [...(results ?? [])].sort((a) => (a.player_id === info?.you ? -1 : 1))
  const offline = snapshot.link !== 'open'
  const lost = mine && mine.outcome !== 'won' && mine.outcome !== 'solved'

  let offer = ''
  if (rematch.gone) offer = `${name} has left, so there is no rematch.`
  else if (rematch.ready) offer = 'The rematch is ready.'
  else if (rematch.mine) offer = `Asked. Waiting for ${name}.`
  else if (rematch.theirs) offer = `${name} wants a rematch.`
  else if (other && !other.connected) offer = `${name} is not here right now.`

  return (
    <section className={lost ? 'result result-bad' : 'result'} aria-labelledby="result-title">
      <h2 id="result-title" tabIndex={-1} ref={focusOnShow}>
        {headline(snapshot)}
      </h2>
      {race ? (
        <table className="scores">
          <thead>
            <tr>
              <th scope="col">Player</th>
              <th scope="col">Time</th>
              <th scope="col">Filled</th>
              <th scope="col">Mistakes</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((result) => (
              <tr key={result.player_id}>
                <th scope="row">{result.player_id === info?.you ? 'You' : name}</th>
                <td>{result.duration_ms === null ? '–' : formatTime(result.duration_ms)}</td>
                <td>{result.filled_cells}</td>
                <td>{result.mistakes ?? '–'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        mine && (
          <Fragment>
            <dl className="stats">
              <div>
                <dt>Time</dt>
                <dd>{formatTime(mine.duration_ms ?? elapsedMs)}</dd>
              </div>
              <div>
                <dt>Cells filled</dt>
                <dd>{mine.filled_cells}</dd>
              </div>
              <div>
                <dt>Team mistakes</dt>
                <dd>{mine.mistakes ?? '–'}</dd>
              </div>
            </dl>
            {rows.some((result) => result.player_id !== info?.you && result.outcome === 'gave_up') && (
              <p>{name} left before the end.</p>
            )}
          </Fragment>
        )
      )}
      {/* The server does not send XP for live games yet. Pass it here when it does. */}
      <XpReward xp={null} />
      <p role="status" className="status">
        {offer}
      </p>
      <div className="result-actions">
        {rematch.ready ? (
          <button type="button" className="primary" onClick={onRematch}>
            Go to the rematch
          </button>
        ) : (
          <button
            type="button"
            className="primary"
            disabled={offline || rematch.mine || rematch.gone}
            onClick={game.askRematch}
          >
            {rematch.theirs ? 'Accept rematch' : 'Rematch'}
          </button>
        )}
        {/* Says so to the server, which then tells the other that there is no rematch. */}
        <button type="button" disabled={offline} onClick={() => game.leave()}>
          Leave
        </button>
      </div>
    </section>
  )
}
