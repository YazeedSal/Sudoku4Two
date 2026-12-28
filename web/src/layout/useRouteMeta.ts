import { useEffect } from 'react'
import { useLocation } from 'react-router'
import { siteUrl } from '../site'

const HOME = 'Sudoku alone, racing a friend on the same grid, or solving one grid together.'

/** The pages that search engines may list. All others ask them not to. */
const PUBLIC: Record<string, string> = {
  '/': HOME,
  '/practice': 'Try a practice sudoku in your browser, with no account.',
  '/levels': 'Numbered sudoku levels from easy to expert.',
  '/levels/easy': 'Easy sudoku levels.',
  '/levels/medium': 'Medium sudoku levels.',
  '/levels/hard': 'Hard sudoku levels.',
  '/levels/expert': 'Expert sudoku levels.',
  '/together': 'Race a friend on the same sudoku, or solve one together.',
  '/tournaments': 'Sudoku tournaments: who solves the most puzzles before the time is up.',
  '/leaderboard': 'The players with the most XP, this week and of all time.',
  '/offline': 'Download sudoku levels and play them without a connection.',
  '/privacy': 'What Sudoku4Two stores, who can see it and how to delete it.',
  '/terms': 'The rules for using Sudoku4Two.',
}

/** The one element of the head that matches, made or removed as needed. */
function head(tag: 'meta' | 'link', key: string, name: string, value: string | null) {
  let element = document.head.querySelector(`${tag}[${key}="${name}"]`)
  if (value === null) return element?.remove()
  if (!element) {
    element = document.head.appendChild(document.createElement(tag))
    element.setAttribute(key, name)
  }
  element.setAttribute(tag === 'link' ? 'href' : 'content', value)
}

export function useRouteMeta() {
  const { pathname } = useLocation()
  useEffect(() => {
    const path = pathname.replace(/(.)\/+$/, '$1')
    const description = Object.hasOwn(PUBLIC, path) ? PUBLIC[path] : null
    head('meta', 'name', 'description', description ?? HOME)
    head('meta', 'name', 'robots', description ? null : 'noindex')
    const site = siteUrl()
    head('link', 'rel', 'canonical', description && site ? site + path : null)
  }, [pathname])
}
