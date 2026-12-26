const WEEK_MS = 7 * 24 * 60 * 60 * 1000

/** The end of the week that starts then, in the visitor's own time. */
export function weekEnd(start: string): string {
  return new Date(Date.parse(start) + WEEK_MS).toLocaleString('en-GB', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    hour: '2-digit',
    minute: '2-digit',
  })
}
