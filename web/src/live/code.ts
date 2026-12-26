/** Room codes: 6 characters, without the ones that look alike (see the contract). */
const CODE = /^[A-HJKMNP-Z2-9]{6}$/

/** As typed or pasted, with any case, spaces or dashes. */
export const tidyCode = (text: string) => text.replace(/[\s-]/g, '').toUpperCase()

export const isCode = (code: string) => CODE.test(code)

export function codeProblem(code: string): string | null {
  if (isCode(code)) return null
  if (code === '') return 'Type the code your friend sent you.'
  if (/[ILO01]/.test(code)) return 'Codes never contain I, L, O, 0 or 1. Please check it.'
  return 'A code has 6 letters and digits.'
}

export const inviteLink = (code: string) => `${window.location.origin}/join/${code}`
