import { useEffect, useState } from 'react'

type Status = 'checking' | 'connected' | 'offline'

export default function App() {
  const [status, setStatus] = useState<Status>('checking')

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/health', { signal: controller.signal })
      .then((response) => setStatus(response.ok ? 'connected' : 'offline'))
      .catch(() => {
        if (!controller.signal.aborted) setStatus('offline')
      })
    return () => controller.abort()
  }, [])

  return (
    <main>
      <h1>Sudoku4Two</h1>
      <p role="status">Server: {status}</p>
    </main>
  )
}
