/**
 * For every date and time shown. The site is in English, so another language of the browser is
 * not used; an English one decides between 8:00 PM and 20:00.
 */
export const DATE_LOCALE = /^en\b/.test(navigator.language) ? navigator.language : 'en-GB'
