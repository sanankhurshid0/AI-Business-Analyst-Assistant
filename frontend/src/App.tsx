import { Route, Routes } from 'react-router-dom'
import { AppLayout } from '@/components/layout/AppLayout'
import { ChatPage } from '@/pages/ChatPage'
import { DashboardDetailPage } from '@/pages/DashboardDetailPage'
import { DashboardsPage } from '@/pages/DashboardsPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { SchemaExplorerPage } from '@/pages/SchemaExplorerPage'

export function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<ChatPage />} />
        <Route path="schema/:table?" element={<SchemaExplorerPage />} />
        <Route path="dashboards" element={<DashboardsPage />} />
        <Route path="dashboards/:id" element={<DashboardDetailPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
