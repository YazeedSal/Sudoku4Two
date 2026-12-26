const SITE = 'https://site.invalid'
// Coming back to these after signing in would be pointless or a loop.
const AUTH_PAGES = ['/sign-in', '/sign-up', '/forgot-password', '/reset-password']

/**
 * A path inside this site, or null. Anything that a browser could read as another site is
 * refused, because the value comes from the address bar.
 */
export function safePath(value: string | null | undefined): string | null {
  // One "/" first, not two. No backslashes (read as "/") or control characters
  // (dropped by URL parsers, so "/\t/host" would become "//host").
  if (!value || !/^\/(?!\/)/.test(value) || /[\\\p{Cc}]/u.test(value)) return null
  const url = new URL(value, SITE)
  // "/..//host" is normalised to the path "//host".
  if (url.origin !== SITE || url.pathname.startsWith('//')) return null
  if (AUTH_PAGES.includes(url.pathname.replace(/\/+$/, ''))) return null
  return url.pathname + url.search + url.hash
}

/** `path`, remembering where to go after signing in or up. */
export function withNext(path: '/sign-in' | '/sign-up' | '/forgot-password', next: string | null) {
  return next && next !== '/' ? `${path}?next=${encodeURIComponent(next)}` : path
}
