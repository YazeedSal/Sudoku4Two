import { useSyncExternalStore } from 'react'

function subscribe(changed: () => void) {
  const observer = new MutationObserver(changed)
  observer.observe(document.body, { childList: true, subtree: true })
  return () => observer.disconnect()
}

const shown = () => document.querySelector('main [role="grid"]') !== null

/** Whether the page has a board on it: then nothing may be put above or over it. */
export const useBoardShown = () => useSyncExternalStore(subscribe, shown)
