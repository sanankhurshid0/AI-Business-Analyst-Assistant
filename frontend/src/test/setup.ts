import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

// jsdom does not implement scrolling.
Element.prototype.scrollIntoView = vi.fn()

// jsdom has no ResizeObserver; Recharts' ResponsiveContainer needs one to exist
// (chart components pass their own `initialDimension` for deterministic sizing
// in tests, so this stub never needs to actually report a size). Assigned
// directly, not via `vi.stubGlobal`, so it survives `vi.unstubAllGlobals()`
// in the `afterEach` below and stays defined for every test file.
class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}
globalThis.ResizeObserver ??= ResizeObserverStub as unknown as typeof ResizeObserver

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})
