// Set when the website is built. Both may be left out.

/** Where people can write to whoever runs the site. */
export const contactEmail = (): string => import.meta.env.VITE_CONTACT_EMAIL ?? ''

/** The site's public address, without a slash at the end. Used for canonical addresses. */
export const siteUrl = (): string => (import.meta.env.VITE_SITE_URL ?? '').replace(/\/+$/, '')
