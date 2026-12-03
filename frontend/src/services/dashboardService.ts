import { apiDelete, apiGet, apiPatch, apiPost } from '@/services/api'
import type {
  DashboardCreateRequest,
  DashboardDetail,
  DashboardRenameRequest,
  DashboardSummary,
  DashboardWidget,
  WidgetCreateRequest,
  WidgetUpdateRequest,
} from '@/types/api'

/**
 * Typed wrappers for `/api/v1/dashboards` (Phase 11C's backend), following
 * the same conventions as `analysisService.ts`/`schemaService.ts`: one
 * function per endpoint, an optional `AbortSignal` passed straight through
 * to `services/api.ts`, and no error handling of its own - a failed request
 * rejects with the existing `ApiError` (`services/api.ts`), which callers
 * already know how to handle.
 *
 * Nothing here runs a widget's saved `question` through the analysis
 * pipeline - that stays `analysisService.runAnalysis`, called directly by
 * `store/dashboardStore.ts` per widget, so there is exactly one
 * analysis-execution path in the frontend, same as in the backend.
 */

export function listDashboards(signal?: AbortSignal): Promise<DashboardSummary[]> {
  return apiGet<DashboardSummary[]>('/api/v1/dashboards', undefined, signal)
}

export function createDashboard(
  payload: DashboardCreateRequest,
  signal?: AbortSignal,
): Promise<DashboardSummary> {
  return apiPost<DashboardSummary>('/api/v1/dashboards', payload, signal)
}

export function getDashboard(dashboardId: number, signal?: AbortSignal): Promise<DashboardDetail> {
  return apiGet<DashboardDetail>(`/api/v1/dashboards/${dashboardId}`, undefined, signal)
}

export function renameDashboard(
  dashboardId: number,
  payload: DashboardRenameRequest,
  signal?: AbortSignal,
): Promise<DashboardSummary> {
  return apiPatch<DashboardSummary>(`/api/v1/dashboards/${dashboardId}`, payload, signal)
}

export function deleteDashboard(dashboardId: number, signal?: AbortSignal): Promise<void> {
  return apiDelete(`/api/v1/dashboards/${dashboardId}`, signal)
}

export function addWidget(
  dashboardId: number,
  payload: WidgetCreateRequest,
  signal?: AbortSignal,
): Promise<DashboardWidget> {
  return apiPost<DashboardWidget>(`/api/v1/dashboards/${dashboardId}/widgets`, payload, signal)
}

export function updateWidget(
  dashboardId: number,
  widgetId: number,
  payload: WidgetUpdateRequest,
  signal?: AbortSignal,
): Promise<DashboardWidget> {
  return apiPatch<DashboardWidget>(
    `/api/v1/dashboards/${dashboardId}/widgets/${widgetId}`,
    payload,
    signal,
  )
}

export function removeWidget(
  dashboardId: number,
  widgetId: number,
  signal?: AbortSignal,
): Promise<void> {
  return apiDelete(`/api/v1/dashboards/${dashboardId}/widgets/${widgetId}`, signal)
}
