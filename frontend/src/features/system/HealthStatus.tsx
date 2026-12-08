import { useEffect, useState } from 'react'
import { fetchHealth } from '../../api/client'

type BackendState = 'checking' | 'online' | 'offline'

const POLL_INTERVAL_MS = 10_000

export function HealthStatus() {
  const [state, setState] = useState<BackendState>('checking')

  useEffect(() => {
    const controller = new AbortController()

    const check = () => {
      fetchHealth(controller.signal)
        .then(() => setState('online'))
        .catch((error: unknown) => {
          if (!controller.signal.aborted) {
            console.warn(error)
            setState('offline')
          }
        })
    }

    check()
    const timer = window.setInterval(check, POLL_INTERVAL_MS)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [])

  const label = { checking: 'Checking backend…', online: 'Backend online', offline: 'Backend offline' }[state]

  return (
    <span className={`health health--${state}`} role="status">
      <span className="health__dot" aria-hidden="true" />
      {label}
    </span>
  )
}
