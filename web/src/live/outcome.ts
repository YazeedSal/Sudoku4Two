/** How a finished game is put into words. */
import type { Snapshot } from './game'
import { otherName, playerNamed } from './names'

export function headline(snapshot: Snapshot): string {
  const { info, results, status } = snapshot
  const mine = results?.find((result) => result.player_id === info?.you)
  const theirs = results?.find((result) => result.player_id !== info?.you)
  const name = otherName(snapshot)
  if (!mine) return 'The game is over.'
  if (info?.mode === 'coop') {
    if (status === 'abandoned') return 'This game was closed.'
    if (mine.outcome !== 'solved') return 'The grid was finished without you.'
    return theirs?.outcome === 'solved' ? 'Solved together!' : 'Solved!'
  }
  if (status === 'abandoned') return 'This race was closed. Nobody won.'
  switch (mine.outcome) {
    case 'won':
      if (theirs?.outcome === 'gave_up') return `You won! ${name} gave up.`
      if (theirs?.outcome === 'abandoned') return `You won! ${name} stayed away.`
      return 'You won!'
    case 'gave_up':
      return `You gave up. ${name} won.`
    case 'abandoned':
      return `You were away too long. ${name} won.`
    default:
      return `${playerNamed(snapshot, false)?.display_name ?? 'Your friend'} won.`
  }
}
