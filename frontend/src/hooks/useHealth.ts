import { useEffect, useState } from 'react'
import { api } from '../services/api'

export type Health = 'checking' | 'connected' | 'degraded' | 'offline'

const INTERVAL_MS = 30_000
const TIMEOUT_MS = 10_000

export function useHealth(): Health {
  const [health, setHealth] = useState<Health>('checking')

  useEffect(() => {
    let stopped = false
    let next: number | undefined

    const poll = async () => {
      const controller = new AbortController()
      const timeout = window.setTimeout(() => controller.abort(), TIMEOUT_MS)
      let result: Health
      try {
        const { status } = await api.health(controller.signal)
        result = status === 'ok' ? 'connected' : 'degraded'
      } catch {
        result = 'offline'
      }
      window.clearTimeout(timeout)
      if (stopped) return
      setHealth(result)
      next = window.setTimeout(poll, INTERVAL_MS)
    }

    poll()
    return () => {
      stopped = true
      window.clearTimeout(next)
    }
  }, [])

  return health
}
