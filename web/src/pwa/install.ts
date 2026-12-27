/** Whether the site can be installed here, and how. */

interface InstallPrompt extends Event {
  prompt(): Promise<unknown>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

/** `prompt`: the browser offers it. `ios`: only by hand, so instructions are shown. */
export type InstallWay = 'prompt' | 'ios' | null

const DISMISSED = 'sudoku4two.installDismissed'

let offered: InstallPrompt | null = null
const listeners = new Set<() => void>()
const changed = () => listeners.forEach((listener) => listener())

function dismissed() {
  try {
    return localStorage.getItem(DISMISSED) === 'true'
  } catch {
    return false
  }
}

const standalone = () =>
  window.matchMedia?.('(display-mode: standalone)').matches === true ||
  (navigator as { standalone?: boolean }).standalone === true

/** Safari on an iPhone or iPad. An iPad says it is a Mac, but has a touch screen. */
function iosSafari() {
  const agent = navigator.userAgent
  const ios =
    /iPhone|iPad|iPod/.test(agent) || (/Macintosh/.test(agent) && navigator.maxTouchPoints > 1)
  return ios && /Safari\//.test(agent) && !/CriOS|FxiOS|EdgiOS|OPiOS/.test(agent)
}

export function installWay(): InstallWay {
  if (dismissed() || standalone()) return null
  if (offered) return 'prompt'
  return iosSafari() ? 'ios' : null
}

export function subscribeInstall(listener: () => void) {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

/** Not offered again in this browser. */
export function dismissInstall() {
  try {
    localStorage.setItem(DISMISSED, 'true')
  } catch {
    offered = null
  }
  changed()
}

/** Opens the browser's own dialog. It can be used once. */
export async function install() {
  const prompt = offered
  if (!prompt) return
  offered = null
  await prompt.prompt()
  const { outcome } = await prompt.userChoice
  // Said no to the browser: that is a no to the entry too.
  if (outcome === 'dismissed') dismissInstall()
  else changed()
}

/** Called before the page is drawn: the browser may offer it very early, and only once. */
export function listenForInstall() {
  window.addEventListener('beforeinstallprompt', (event) => {
    // The browser's own banner could cover a board; the entry on the home page is used.
    event.preventDefault()
    offered = event as InstallPrompt
    changed()
  })
  window.addEventListener('appinstalled', () => {
    offered = null
    changed()
  })
}
