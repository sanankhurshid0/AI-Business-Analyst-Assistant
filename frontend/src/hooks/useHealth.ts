import { useEffect, useState } from 'react'
import { getHealth } from '@/services/healthService'
import type { HealthResponse } from '@/types/api'

export type BackendStatus = 'checking' | 'online' | 'degraded' | 'offline'

/** Poll the backend health endpoint. */
export function useHealth(intervalMs = 30_000): {
  status: BackendStatus
  health: HealthResponse | undefined
} {
  const [state, setState] = useState<{ status: BackendStatus; health?: HealthResponse }>({
    status: 'checking',
  })

  useEffect(() => {
    let active = true

    async function check(): Promise<void> {
      try {
        const health = await getHealth()
        if (active) setState({ status: health.status === 'ok' ? 'online' : 'degraded', health })
      } catch {
        if (active) setState({ status: 'offline' })
      }
    }

    void check()
    const timer = setInterval(() => void check(), intervalMs)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [intervalMs])

  return { status: state.status, health: state.health }
}
