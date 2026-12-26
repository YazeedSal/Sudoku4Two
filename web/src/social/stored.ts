// Small lists remembered for this tab. Without storage they last until the page is reloaded.
export function readList(key: string): string[] {
  try {
    const value: unknown = JSON.parse(sessionStorage.getItem(key) ?? '[]')
    return Array.isArray(value) ? value.filter((item) => typeof item === 'string') : []
  } catch {
    return []
  }
}

export function writeList(key: string, list: Iterable<string>) {
  try {
    // Only the latest matter, so the list never grows without end.
    sessionStorage.setItem(key, JSON.stringify([...list].slice(-200)))
  } catch {
    // Storage is full or switched off.
  }
}
