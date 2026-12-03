import { useEffect, useEffectEvent, useState } from 'react'
import { ApiError, toApiError } from '@/services/api'

interface Result<T> {
  key: string
  data?: T
  error?: ApiError
}

export interface QueryState<T> {
  data: T | undefined
  error: ApiError | undefined
  loading: boolean
  reload: () => void
}

/**
 * Run an async request whenever ``deps`` change, aborting the previous one.
 *
 * ``loading`` is derived (the stored result belongs to an older key) instead of being set
 * inside the effect, which keeps renders consistent when the inputs change quickly.
 */
export function useApiQuery<T>(
  fetcher: (signal: AbortSignal) => Promise<T>,
  deps: readonly unknown[],
): QueryState<T> {
  const [reloadCount, setReloadCount] = useState(0)
  const [result, setResult] = useState<Result<T>>({ key: '' })
  const key = JSON.stringify([...deps, reloadCount])
  const run = useEffectEvent(fetcher)

  useEffect(() => {
    const controller = new AbortController()
    run(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setResult({ key, data })
      },
      (error: unknown) => {
        if (!controller.signal.aborted) setResult({ key, error: toApiError(error) })
      },
    )
    return () => controller.abort()
  }, [key])

  const current = result.key === key
  return {
    data: current ? result.data : undefined,
    error: current ? result.error : undefined,
    loading: !current,
    reload: () => setReloadCount((count) => count + 1),
  }
}
