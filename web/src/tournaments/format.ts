import { DIFFICULTY_NAMES, formatTime } from '../game/format'
import { DATE_LOCALE } from '../dates'
import type { Tournament, TournamentDifficulty } from '../contract/rest'

export const difficultyName = (difficulty: TournamentDifficulty) =>
  difficulty === 'mix' ? 'Easy to expert' : DIFFICULTY_NAMES[difficulty]

export const minutesOf = (t: Pick<Tournament, 'starts_at' | 'ends_at'>) =>
  Math.round((Date.parse(t.ends_at) - Date.parse(t.starts_at)) / 60_000)

/** In the visitor's own time zone. */
export const localTime = (iso: string) =>
  new Intl.DateTimeFormat(DATE_LOCALE, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(iso))

export function countdown(ms: number): string {
  // Rounded up, so that it says 0:01 until the moment itself.
  const seconds = Math.max(0, Math.ceil(ms / 1000))
  if (seconds < 3600) return formatTime(seconds * 1000)
  const minutes = Math.floor(seconds / 60)
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} h ${minutes % 60} min`
  const days = Math.floor(hours / 24)
  return `${days} ${days === 1 ? 'day' : 'days'} ${hours % 24} h`
}

export const players = (count: number) => `${count} ${count === 1 ? 'player' : 'players'}`
