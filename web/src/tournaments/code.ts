/** Join codes as people type them: any case, with spaces or dashes. */
export function normaliseCode(typed: string): string | null {
  const code = typed.replace(/[\s-]/g, '').toUpperCase()
  return /^[A-HJKMNP-Z2-9]{6}$/.test(code) ? code : null
}

export const CODE_ERROR = 'A code is 6 letters and digits. It never has I, L, O, 0 or 1.'

export const inviteLink = (code: string) => `${window.location.origin}/tournaments/join/${code}`
