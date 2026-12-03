import { BarChart3, Database, LayoutDashboard, MessageSquare } from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'
import { StatusBadge } from '@/components/layout/StatusBadge'
import { cn } from '@/lib/utils'

const NAV_ITEMS = [
  { to: '/', label: 'Chat', icon: MessageSquare, end: true },
  { to: '/dashboards', label: 'Dashboards', icon: LayoutDashboard, end: false },
  { to: '/schema', label: 'Schema Explorer', icon: Database, end: false },
]

export function AppLayout() {
  return (
    <div className="flex h-full flex-col md:flex-row">
      <aside className="flex shrink-0 flex-col gap-4 border-b bg-card p-4 md:w-64 md:border-r md:border-b-0">
        <div className="flex items-center gap-2 font-semibold">
          <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <BarChart3 className="size-4" aria-hidden />
          </span>
          AI Business Analyst
        </div>
        <nav aria-label="Main" className="flex gap-1 md:flex-col">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors hover:bg-accent',
                  isActive && 'bg-accent text-accent-foreground',
                )
              }
            >
              <Icon className="size-4" aria-hidden />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="md:mt-auto">
          <StatusBadge />
        </div>
      </aside>
      <main className="min-h-0 min-w-0 flex-1">
        <Outlet />
      </main>
    </div>
  )
}
