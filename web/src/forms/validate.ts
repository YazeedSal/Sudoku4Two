// The same limits as the server's contract. The server checks them again.
const length = (value: string) => [...value].length

export const USERNAME_HINT = '3 to 20 letters, digits or _'
export const PASSWORD_HINT = 'At least 8 characters'
export const USERNAME_ERROR = 'Use 3 to 20 letters, digits or _, without spaces.'
export const EMAIL_ERROR = 'Enter an email address, like name@example.com.'
export const PASSWORD_ERROR = 'Use 8 to 128 characters.'
export const NAME_ERROR = 'Use 1 to 30 ordinary characters.'

export const checkUsername = (value: string) =>
  /^[A-Za-z0-9_]{3,20}$/.test(value) ? undefined : USERNAME_ERROR

export const checkEmail = (value: string) =>
  value.length <= 254 && /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value) ? undefined : EMAIL_ERROR

export const checkNewPassword = (value: string) =>
  length(value) >= 8 && length(value) <= 128 ? undefined : PASSWORD_ERROR

export const checkGiven = (value: string, message: string) => (value ? undefined : message)

export const checkName = (value: string) =>
  length(value) >= 1 && length(value) <= 30 ? undefined : NAME_ERROR
