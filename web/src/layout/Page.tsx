import type { ReactNode } from 'react'
import { usePageTitle } from './usePageTitle'

interface Props {
  title: string
  /** The heading, where it says more than the title of the tab. */
  heading?: string
  documentTitle?: string | null
  children: ReactNode
}

export function Page({ title, heading = title, documentTitle = title, children }: Props) {
  usePageTitle(documentTitle)
  return (
    <div className="page">
      {/* Gets the focus after navigation: see Layout. */}
      <h1 tabIndex={-1}>{heading}</h1>
      {children}
    </div>
  )
}
