import { create } from 'zustand'
import { runAnalysis } from '@/services/analysisService'
import { type ApiError, toApiError } from '@/services/api'
import {
  addWidget as addWidgetApi,
  createDashboard as createDashboardApi,
  deleteDashboard as deleteDashboardApi,
  getDashboard,
  listDashboards,
  removeWidget as removeWidgetApi,
  renameDashboard as renameDashboardApi,
  updateWidget as updateWidgetApi,
} from '@/services/dashboardService'
import type {
  AnalysisResponse,
  DashboardDetail,
  DashboardSummary,
  DashboardWidget,
  WidgetUpdateRequest,
} from '@/types/api'

export type WidgetAnalysisStatus = 'loading' | 'success' | 'error'

/** One widget's independent analysis run - never affected by another widget's state. */
export interface WidgetAnalysisState {
  status: WidgetAnalysisStatus
  response?: AnalysisResponse
  error?: ApiError
}

interface DashboardState {
  dashboards: DashboardSummary[]
  dashboardsLoading: boolean
  dashboardsError: ApiError | undefined

  currentDashboard: DashboardDetail | undefined
  currentDashboardLoading: boolean
  currentDashboardError: ApiError | undefined

  /** Keyed by widget id - independent of which dashboard is "current". */
  widgetAnalyses: Record<number, WidgetAnalysisState>

  loadDashboards: () => Promise<void>
  createDashboard: (name: string) => Promise<DashboardSummary | undefined>
  renameDashboard: (dashboardId: number, name: string) => Promise<void>
  deleteDashboard: (dashboardId: number) => Promise<void>
  loadDashboard: (dashboardId: number) => Promise<void>
  addWidget: (dashboardId: number, title: string, question: string) => Promise<void>
  updateWidget: (
    dashboardId: number,
    widgetId: number,
    payload: WidgetUpdateRequest,
  ) => Promise<void>
  removeWidget: (dashboardId: number, widgetId: number) => Promise<void>
  /** Re-runs one widget's saved question. Exposed for a "retry" action after a failure. */
  runWidgetAnalysis: (widget: DashboardWidget) => Promise<void>
  reset: () => void
}

/**
 * Cancellation/staleness bookkeeping, deliberately kept out of the reactive
 * store state - the same split `hooks/useApiQuery.ts` makes between its
 * `AbortController` and the `result` it publishes. A widget's analysis run
 * is aborted and superseded by generation number together: aborting a
 * `fetch` stops the network call, but a mocked or already-resolved promise
 * in a test can still settle after `abort()`, so every resolution is also
 * checked against the generation recorded when it started.
 */
let dashboardLoadController: AbortController | undefined
let dashboardLoadToken = 0
const widgetControllers = new Map<number, AbortController>()
const widgetGenerations = new Map<number, number>()

function abortWidget(widgetId: number): void {
  widgetControllers.get(widgetId)?.abort()
  widgetControllers.delete(widgetId)
}

/** Fully retires a widget's bookkeeping - used when the widget itself is gone. */
function forgetWidget(widgetId: number): void {
  abortWidget(widgetId)
  widgetGenerations.delete(widgetId)
}

function abortAllWidgets(): void {
  for (const controller of widgetControllers.values()) controller.abort()
  widgetControllers.clear()
  widgetGenerations.clear()
}

export const useDashboardStore = create<DashboardState>((set, get) => ({
  dashboards: [],
  dashboardsLoading: false,
  dashboardsError: undefined,

  currentDashboard: undefined,
  currentDashboardLoading: false,
  currentDashboardError: undefined,

  widgetAnalyses: {},

  loadDashboards: async () => {
    set({ dashboardsLoading: true, dashboardsError: undefined })
    try {
      const dashboards = await listDashboards()
      set({ dashboards, dashboardsLoading: false })
    } catch (error) {
      set({ dashboardsError: toApiError(error), dashboardsLoading: false })
    }
  },

  createDashboard: async (name) => {
    try {
      const summary = await createDashboardApi({ name })
      set((state) => ({ dashboards: [...state.dashboards, summary] }))
      return summary
    } catch (error) {
      set({ dashboardsError: toApiError(error) })
      return undefined
    }
  },

  renameDashboard: async (dashboardId, name) => {
    try {
      const summary = await renameDashboardApi(dashboardId, { name })
      set((state) => ({
        dashboards: state.dashboards.map((d) => (d.id === dashboardId ? summary : d)),
        currentDashboard:
          state.currentDashboard?.id === dashboardId
            ? { ...state.currentDashboard, name: summary.name, updated_at: summary.updated_at }
            : state.currentDashboard,
      }))
    } catch (error) {
      set({ dashboardsError: toApiError(error) })
    }
  },

  deleteDashboard: async (dashboardId) => {
    try {
      await deleteDashboardApi(dashboardId)
      set((state) => {
        const isCurrent = state.currentDashboard?.id === dashboardId
        if (isCurrent) abortAllWidgets()
        return {
          dashboards: state.dashboards.filter((d) => d.id !== dashboardId),
          currentDashboard: isCurrent ? undefined : state.currentDashboard,
          widgetAnalyses: isCurrent ? {} : state.widgetAnalyses,
        }
      })
    } catch (error) {
      set({ dashboardsError: toApiError(error) })
    }
  },

  loadDashboard: async (dashboardId) => {
    // Switching dashboards (or reloading the same one) retires every
    // in-flight widget request from whatever was loaded before: their
    // results, if any arrive, must never land in the new dashboard's state.
    dashboardLoadController?.abort()
    abortAllWidgets()
    const controller = new AbortController()
    dashboardLoadController = controller
    const token = ++dashboardLoadToken

    set({
      currentDashboard: undefined,
      currentDashboardLoading: true,
      currentDashboardError: undefined,
      widgetAnalyses: {},
    })

    try {
      const detail = await getDashboard(dashboardId, controller.signal)
      if (token !== dashboardLoadToken) return // superseded by a newer loadDashboard call
      set({ currentDashboard: detail, currentDashboardLoading: false })
      for (const widget of detail.widgets) {
        void get().runWidgetAnalysis(widget)
      }
    } catch (error) {
      if (controller.signal.aborted || token !== dashboardLoadToken) return
      set({ currentDashboardError: toApiError(error), currentDashboardLoading: false })
    }
  },

  addWidget: async (dashboardId, title, question) => {
    try {
      const widget = await addWidgetApi(dashboardId, { title, question })
      set((state) =>
        state.currentDashboard?.id === dashboardId && state.currentDashboard
          ? {
              currentDashboard: {
                ...state.currentDashboard,
                widgets: [...state.currentDashboard.widgets, widget],
              },
            }
          : {},
      )
      void get().runWidgetAnalysis(widget)
    } catch (error) {
      set({ currentDashboardError: toApiError(error) })
    }
  },

  updateWidget: async (dashboardId, widgetId, payload) => {
    try {
      const updated = await updateWidgetApi(dashboardId, widgetId, payload)
      set((state) => {
        if (state.currentDashboard?.id !== dashboardId) return {}
        const widgets = state.currentDashboard.widgets
          .map((w) => (w.id === widgetId ? updated : w))
          .sort((a, b) => a.position - b.position)
        return { currentDashboard: { ...state.currentDashboard, widgets } }
      })
      // A position-only or title-only change doesn't make the widget's
      // existing analysis stale; a changed question does, so only that
      // case re-runs it.
      if (payload.question !== undefined) {
        void get().runWidgetAnalysis(updated)
      }
    } catch (error) {
      set({ currentDashboardError: toApiError(error) })
    }
  },

  removeWidget: async (dashboardId, widgetId) => {
    try {
      await removeWidgetApi(dashboardId, widgetId)
      forgetWidget(widgetId)
      set((state) => {
        const widgetAnalyses = { ...state.widgetAnalyses }
        delete widgetAnalyses[widgetId]
        if (state.currentDashboard?.id !== dashboardId) return { widgetAnalyses }
        const widgets = state.currentDashboard.widgets.filter((w) => w.id !== widgetId)
        return { currentDashboard: { ...state.currentDashboard, widgets }, widgetAnalyses }
      })
    } catch (error) {
      set({ currentDashboardError: toApiError(error) })
    }
  },

  runWidgetAnalysis: async (widget) => {
    abortWidget(widget.id) // a request already in flight for this widget is superseded
    const controller = new AbortController()
    widgetControllers.set(widget.id, controller)
    const generation = (widgetGenerations.get(widget.id) ?? 0) + 1
    widgetGenerations.set(widget.id, generation)

    set((state) => ({
      widgetAnalyses: { ...state.widgetAnalyses, [widget.id]: { status: 'loading' } },
    }))

    try {
      const response = await runAnalysis(widget.question, controller.signal)
      if (widgetGenerations.get(widget.id) !== generation) return // superseded or removed
      set((state) => ({
        widgetAnalyses: { ...state.widgetAnalyses, [widget.id]: { status: 'success', response } },
      }))
    } catch (error) {
      if (controller.signal.aborted || widgetGenerations.get(widget.id) !== generation) return
      set((state) => ({
        widgetAnalyses: {
          ...state.widgetAnalyses,
          [widget.id]: { status: 'error', error: toApiError(error) },
        },
      }))
    }
  },

  reset: () => {
    dashboardLoadController?.abort()
    abortAllWidgets()
    dashboardLoadController = undefined
    dashboardLoadToken += 1
    set({
      dashboards: [],
      dashboardsLoading: false,
      dashboardsError: undefined,
      currentDashboard: undefined,
      currentDashboardLoading: false,
      currentDashboardError: undefined,
      widgetAnalyses: {},
    })
  },
}))
