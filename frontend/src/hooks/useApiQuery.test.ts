import { act, renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { useApiQuery } from '@/hooks/useApiQuery'
import { ApiError } from '@/services/api'

describe('useApiQuery', () => {
  it('starts loading, then exposes the data', async () => {
    const { result } = renderHook(() => useApiQuery(() => Promise.resolve('ready'), []))

    expect(result.current.loading).toBe(true)
    await waitFor(() => expect(result.current.data).toBe('ready'))
    expect(result.current.loading).toBe(false)
    expect(result.current.error).toBeUndefined()
  })

  it('exposes failures as ApiError', async () => {
    const { result } = renderHook(() =>
      useApiQuery(() => Promise.reject(new ApiError(503, 'service_unavailable', 'No tables')), []),
    )

    await waitFor(() => expect(result.current.error?.code).toBe('service_unavailable'))
    expect(result.current.data).toBeUndefined()
  })

  it('reload runs the request again', async () => {
    const fetcher = vi.fn(() => Promise.resolve('value'))
    const { result } = renderHook(() => useApiQuery(fetcher, []))
    await waitFor(() => expect(result.current.data).toBe('value'))

    act(() => result.current.reload())

    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2))
  })

  it('aborts the previous request when the inputs change', async () => {
    const signals: AbortSignal[] = []
    const fetcher = (signal: AbortSignal) => {
      signals.push(signal)
      return new Promise<string>(() => {})
    }
    const { rerender } = renderHook(({ id }) => useApiQuery(fetcher, [id]), {
      initialProps: { id: 1 },
    })

    rerender({ id: 2 })

    await waitFor(() => expect(signals).toHaveLength(2))
    expect(signals[0]?.aborted).toBe(true)
    expect(signals[1]?.aborted).toBe(false)
  })
})
