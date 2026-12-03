import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/services/api'
import {
  addWidget,
  createDashboard,
  deleteDashboard,
  getDashboard,
  listDashboards,
  removeWidget,
  renameDashboard,
  updateWidget,
} from '@/services/dashboardService'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function errorResponse(code: string, message: string, status = 400): Response {
  return jsonResponse({ error: { code, message } }, status)
}

function stubFetch(response: Response): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn(() => Promise.resolve(response))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const summary = {
  id: 1,
  name: 'Sales overview',
  widget_count: 0,
  created_at: '2026-10-18T00:00:00Z',
  updated_at: '2026-10-18T00:00:00Z',
}

const widget = {
  id: 1,
  position: 0,
  title: 'Revenue',
  question: 'Total revenue',
  created_at: '2026-10-18T00:00:00Z',
}

const detail = { ...summary, widgets: [widget] }

afterEach(() => vi.unstubAllGlobals())

describe('listDashboards', () => {
  it('gets the dashboard list', async () => {
    const fetchMock = stubFetch(jsonResponse([summary]))

    await expect(listDashboards()).resolves.toEqual([summary])

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/dashboards',
      expect.objectContaining({ headers: { Accept: 'application/json' } }),
    )
  })

  it('surfaces a backend error as an ApiError', async () => {
    stubFetch(errorResponse('internal_error', 'boom', 500))

    await expect(listDashboards()).rejects.toBeInstanceOf(ApiError)
  })

  it('passes an AbortSignal through', async () => {
    const fetchMock = stubFetch(jsonResponse([]))
    const controller = new AbortController()

    await listDashboards(controller.signal)

    expect(fetchMock).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({ signal: controller.signal }),
    )
  })
})

describe('createDashboard', () => {
  it('posts the name and returns the created summary', async () => {
    const fetchMock = stubFetch(jsonResponse(summary))

    await expect(createDashboard({ name: 'Sales overview' })).resolves.toEqual(summary)

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/dashboards',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ name: 'Sales overview' }) }),
    )
  })

  it('surfaces the dashboard-limit error', async () => {
    stubFetch(errorResponse('bad_request', 'The maximum of 50 dashboards already exists.'))

    await expect(createDashboard({ name: 'One too many' })).rejects.toMatchObject({
      code: 'bad_request',
    })
  })
})

describe('getDashboard', () => {
  it('gets one dashboard by id', async () => {
    const fetchMock = stubFetch(jsonResponse(detail))

    await expect(getDashboard(1)).resolves.toEqual(detail)

    expect(fetchMock).toHaveBeenCalledWith('/api/v1/dashboards/1', expect.anything())
  })

  it('surfaces an unknown dashboard as a not-found ApiError', async () => {
    stubFetch(errorResponse('not_found', 'Dashboard 999 does not exist.', 404))

    await expect(getDashboard(999)).rejects.toMatchObject({ status: 404, code: 'not_found' })
  })
})

describe('renameDashboard', () => {
  it('patches the name and returns the renamed summary', async () => {
    const renamed = { ...summary, name: 'New name' }
    const fetchMock = stubFetch(jsonResponse(renamed))

    await expect(renameDashboard(1, { name: 'New name' })).resolves.toEqual(renamed)

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/dashboards/1',
      expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ name: 'New name' }) }),
    )
  })

  it('surfaces a validation error for an empty name', async () => {
    stubFetch(errorResponse('request_validation_error', 'Request validation failed.', 422))

    await expect(renameDashboard(1, { name: '' })).rejects.toMatchObject({
      code: 'request_validation_error',
    })
  })
})

describe('deleteDashboard', () => {
  it('sends DELETE and resolves to undefined on a 204', async () => {
    const fetchMock = stubFetch(new Response(null, { status: 204 }))

    await expect(deleteDashboard(1)).resolves.toBeUndefined()

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/dashboards/1',
      expect.objectContaining({ method: 'DELETE' }),
    )
  })

  it('surfaces an unknown dashboard as a not-found ApiError', async () => {
    stubFetch(errorResponse('not_found', 'Dashboard 999 does not exist.', 404))

    await expect(deleteDashboard(999)).rejects.toMatchObject({ status: 404 })
  })
})

describe('addWidget', () => {
  it('posts the title and question and returns the created widget', async () => {
    const fetchMock = stubFetch(jsonResponse(widget))

    await expect(addWidget(1, { title: 'Revenue', question: 'Total revenue' })).resolves.toEqual(
      widget,
    )

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/dashboards/1/widgets',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ title: 'Revenue', question: 'Total revenue' }),
      }),
    )
  })

  it('surfaces the widget-limit error', async () => {
    stubFetch(errorResponse('bad_request', 'This dashboard already has the maximum of 20 widgets.'))

    await expect(addWidget(1, { title: 'One too many', question: 'Q' })).rejects.toMatchObject({
      code: 'bad_request',
    })
  })
})

describe('updateWidget', () => {
  it('patches title/question/position and returns the updated widget', async () => {
    const updated = { ...widget, position: 2 }
    const fetchMock = stubFetch(jsonResponse(updated))

    await expect(updateWidget(1, 1, { position: 2 })).resolves.toEqual(updated)

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/dashboards/1/widgets/1',
      expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ position: 2 }) }),
    )
  })

  it('surfaces a widget belonging to a different dashboard as not found', async () => {
    stubFetch(errorResponse('not_found', 'Widget 1 does not exist on dashboard 2.', 404))

    await expect(updateWidget(2, 1, { title: 'Hijacked' })).rejects.toMatchObject({
      status: 404,
      code: 'not_found',
    })
  })
})

describe('removeWidget', () => {
  it('sends DELETE and resolves to undefined on a 204', async () => {
    const fetchMock = stubFetch(new Response(null, { status: 204 }))

    await expect(removeWidget(1, 1)).resolves.toBeUndefined()

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/dashboards/1/widgets/1',
      expect.objectContaining({ method: 'DELETE' }),
    )
  })

  it('surfaces an unknown widget as a not-found ApiError', async () => {
    stubFetch(errorResponse('not_found', 'Widget 999 does not exist on dashboard 1.', 404))

    await expect(removeWidget(1, 999)).rejects.toMatchObject({ status: 404 })
  })

  it('passes an AbortSignal through', async () => {
    const fetchMock = stubFetch(new Response(null, { status: 204 }))
    const controller = new AbortController()

    await removeWidget(1, 1, controller.signal)

    expect(fetchMock).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({ signal: controller.signal }),
    )
  })
})
