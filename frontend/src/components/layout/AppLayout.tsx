
import {
  BarChart3,
  Database,
  LayoutDashboard,
  MessageSquare,
  Sparkles,
  ChevronRight,
} from 'lucide-react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { StatusBadge } from '@/components/layout/StatusBadge'
import { cn } from '@/lib/utils'

const NAV_ITEMS = [
  { to: '/', label: 'AI Workspace', icon: MessageSquare, end: true },
  { to: '/dashboards', label: 'Dashboards', icon: LayoutDashboard, end: false },
  { to: '/schema', label: 'Schema Explorer', icon: Database, end: false },
]

export function AppLayout() {
  const location = useLocation()

  const currentPage =
    NAV_ITEMS.find((item) =>
      item.end
        ? location.pathname === '/'
        : location.pathname.startsWith(item.to),
    )?.label ?? 'Workspace'

  return (
    <div className="flex min-h-screen flex-col bg-background md:h-screen md:overflow-hidden md:flex-row">
      {/* Sidebar */}
      <aside className="brand-sidebar flex shrink-0 flex-col border-b border-white/10 md:min-h-screen md:w-[264px] md:border-b-0 md:border-r">
        {/* Brand */}
        <div className="flex items-center gap-3 border-b border-white/10 px-6 py-6">
          <div className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-[#B7FF59] text-[#191C19]">
            <BarChart3 className="size-6" strokeWidth={2.5} />
          </div>

          <div className="min-w-0">
            <h1 className="text-[15px] font-bold tracking-tight text-white">
              Insight<span className="text-[#B7FF59]">AI</span>
            </h1>
            <p className="mt-0.5 text-[10px] font-medium uppercase tracking-[0.16em] text-white/45">
              Business intelligence
            </p>
          </div>
        </div>

        {/* Workspace label */}
        <div className="px-5 pb-2 pt-7">
          <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-white/35">
            Workspace
          </p>
        </div>

        {/* Navigation */}
        <nav
          aria-label="Main navigation"
          className="flex gap-2 px-3 pb-4 md:flex-col"
        >
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  'group flex min-w-0 flex-1 items-center gap-3 rounded-xl px-3 py-3 text-left text-sm font-medium transition-all duration-200 md:flex-none',
                  'text-white/60 hover:bg-white/[0.06] hover:text-white',
                  isActive &&
                    'bg-[#B7FF59] text-[#191C19] shadow-[0_4px_18px_rgba(183,255,89,0.12)] hover:bg-[#B7FF59] hover:text-[#191C19]',
                )
              }
            >
              <Icon className="size-[18px] shrink-0" aria-hidden />
              <span className="truncate">{label}</span>
              <ChevronRight className="ml-auto hidden size-4 opacity-50 md:block" />
            </NavLink>
          ))}
        </nav>

        {/* AI assistant card */}
        <div className="mx-4 mb-5 mt-2 hidden rounded-2xl border border-white/10 bg-white/[0.045] p-4 md:block">
          <div className="mb-3 flex size-9 items-center justify-center rounded-xl bg-[#B7FF59]/15 text-[#B7FF59]">
            <Sparkles className="size-5" />
          </div>

          <p className="text-sm font-semibold text-white">
            Your AI Analyst
          </p>
          <p className="mt-1 text-xs leading-relaxed text-white/45">
            Turn business questions into actionable insights.
          </p>
        </div>

        {/* Connection status */}
        <div className="mt-auto border-t border-white/10 p-5">
          <div className="mb-3 flex items-center gap-2">
            <span className="size-2 rounded-full bg-[#B7FF59] shadow-[0_0_8px_rgba(183,255,89,0.6)]" />
            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-white/45">
              System status
            </p>
          </div>

          <div className="rounded-xl bg-white/[0.045] p-3 [&_span]:text-white/60">
            <StatusBadge />
          </div>
        </div>

        {/* Footer */}
        <div className="border-t border-white/10 px-5 py-3">
          <p className="text-[10px] text-white/30">
            AI Business Analyst Assistant
          </p>
        </div>
      </aside>

      {/* Main workspace */}
      <div className="flex min-w-0 flex-1 flex-col md:min-h-0 md:overflow-hidden">
        {/* Top header */}
        <header className="sticky top-0 z-20 flex min-h-[76px] items-center justify-between border-b border-border bg-card/95 px-5 backdrop-blur-md md:px-9">
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-[0.17em] text-muted-foreground">
              Retail Analytics / Workspace
            </p>
            <h2 className="mt-1 text-lg font-bold tracking-tight text-foreground">
              {currentPage}
            </h2>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden items-center gap-2 rounded-full border border-border bg-background px-3 py-2 sm:flex">
              <span className="size-2 rounded-full bg-[#91D936]" />
              <span className="text-xs font-medium text-muted-foreground">
                Retail database
              </span>
            </div>

            <div className="flex size-9 items-center justify-center rounded-full bg-[#B7FF59] text-xs font-bold text-[#191C19]">
              AI
            </div>
          </div>
        </header>

        {/* Page content */}
        <main className="min-h-0 min-w-0 flex-1 overflow-y-auto p-4 md:p-8">
          <div className="mx-auto w-full max-w-[1500px]">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
