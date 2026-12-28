import { Component, type ReactNode } from 'react'

/** A mistake while drawing the site must not leave an empty page. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="app">
        <div className="page" role="alert">
          <h1>Something went wrong</h1>
          <p>The page stopped working. Reloading it usually helps.</p>
          <button type="button" className="button-primary" onClick={() => location.reload()}>
            Reload
          </button>
        </div>
      </main>
    )
  }
}
