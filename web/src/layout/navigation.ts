/**
 * The entries of the main navigation, in order: one line each. `count: 'social'` shows the
 * number of friend requests and invitations on that entry.
 */
export interface Entry {
  to: string
  label: string
  count?: 'social'
}

export const NAVIGATION: readonly Entry[] = [
  { to: '/together', label: 'Play together' },
  { to: '/levels', label: 'Levels' },
  { to: '/practice', label: 'Practice' },
  { to: '/tournaments', label: 'Tournaments' },
  { to: '/friends', label: 'Friends', count: 'social' },
  { to: '/leaderboard', label: 'Leaderboard' },
  { to: '/profile', label: 'Profile' },
]
