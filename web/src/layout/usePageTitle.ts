import { useEffect } from 'react'

export function usePageTitle(title: string | null) {
  useEffect(() => {
    document.title = title ? `${title} - Sudoku4Two` : 'Sudoku4Two'
  }, [title])
}
