import { useSearchParams } from 'react-router'
import { safePath } from '../safePath'

/** Where to go after signing in or up: a path inside the site, or null. */
export function useNext(): string | null {
  const [search] = useSearchParams()
  return safePath(search.get('next'))
}
