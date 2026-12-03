import { apiGet } from '@/services/api'
import type { HealthResponse } from '@/types/api'

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiGet<HealthResponse>('/health', undefined, signal)
}
