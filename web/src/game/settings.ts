import { useState } from 'react'

const KEY = 'sudoku4two.showMistakes'

// Storage can be missing or refuse access (private windows, blocked cookies).
export function storedShowMistakes(): boolean {
  try {
    return localStorage.getItem(KEY) !== 'false'
  } catch {
    return true
  }
}

function save(value: boolean) {
  try {
    localStorage.setItem(KEY, String(value))
  } catch {
    // The choice then lasts until the page is closed.
  }
}

export function useShowMistakes(): [boolean, (value: boolean) => void] {
  const [value, setValue] = useState(storedShowMistakes)
  return [
    value,
    (next) => {
      setValue(next)
      save(next)
    },
  ]
}
