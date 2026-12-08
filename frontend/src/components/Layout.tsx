import { useState } from 'react'
import { NavLink, Outlet } from 'react-router'
import { useAuth } from '../hooks/useAuth'
import { usePolling } from '../hooks/usePolling'
import { useTheme } from '../hooks/useTheme'
import { NAV_SECTIONS } from '../navigation'
import { api } from '../services/api'
import { cx } from '../lib/cx'
import { Badge, Button } from './ui'

interface Health {
  status: string
  llm_connected: boolean
  mock_mode: boolean
}

function ServerStatus() {
  const { data, error } = usePolling(() => api<Health>('/health'), 10000)
  if (error) return <Badge tone="red">Server offline</Badge>
  if (!data) return <Badge>Checking…</Badge>
  return (
    <div className="flex items-center gap-2">
      <Badge tone="green">Server online</Badge>
      <Badge tone={data.llm_connected ? 'green' : 'red'}>
        {data.llm_connected ? 'Ollama connected' : 'Ollama offline'}
      </Badge>
      {data.mock_mode && <Badge tone="amber">MOCK</Badge>}
    </div>
  )
}

export function Layout() {
  const [open, setOpen] = useState(false)
  const { theme, toggle } = useTheme()
  const { principal, logout } = useAuth()

  return (
    <div className="flex h-full">
      <aside
        className={cx(
          'fixed inset-y-0 left-0 z-30 w-60 shrink-0 overflow-y-auto border-r border-slate-200 bg-white transition-transform md:static md:translate-x-0 dark:border-navy-700 dark:bg-navy-900',
          open ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        <div className="flex h-14 items-center gap-2 border-b border-slate-200 px-4 dark:border-navy-700">
          <span className="flex h-7 w-7 items-center justify-center rounded bg-blue-600 text-xs font-bold text-white">
            AI
          </span>
          <span className="text-sm font-semibold">Personal AI Platform</span>
        </div>
        <nav className="p-2">
          {NAV_SECTIONS.map((section) => (
            <div key={section.title} className="mb-3">
              <div className="px-2 py-1 text-[11px] font-semibold tracking-wider text-slate-400 uppercase dark:text-slate-500">
                {section.title}
              </div>
              {section.items.map((item) => (
                <NavLink
                  key={item.path}
                  to={item.path}
                  end={item.path === '/'}
                  onClick={() => setOpen(false)}
                  className={({ isActive }) =>
                    cx(
                      'flex items-center justify-between rounded-md px-2 py-1.5 text-sm',
                      isActive
                        ? 'bg-blue-600/10 font-medium text-blue-700 dark:bg-blue-500/15 dark:text-blue-300'
                        : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-navy-800',
                    )
                  }
                >
                  {item.label}
                  {item.phase && <span className="text-[10px] text-slate-400 dark:text-slate-500">Soon</span>}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
      </aside>
      {open && (
        <button
          type="button"
          aria-label="Close menu"
          className="fixed inset-0 z-20 bg-black/40 md:hidden"
          onClick={() => setOpen(false)}
        />
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-2 border-b border-slate-200 bg-white px-3 md:px-5 dark:border-navy-700 dark:bg-navy-900">
          <div className="flex items-center gap-2">
            <Button variant="ghost" className="md:hidden" aria-label="Open menu" onClick={() => setOpen(true)}>
              ☰
            </Button>
            <div className="hidden sm:block">
              <ServerStatus />
            </div>
          </div>
          <div className="flex items-center gap-2 text-sm">
            <span className="hidden text-slate-500 lg:inline dark:text-slate-400">
              Key: {principal?.name} ({principal?.scopes.join(', ')})
            </span>
            <Button variant="ghost" onClick={toggle} aria-label="Toggle theme">
              {theme === 'dark' ? 'Light' : 'Dark'}
            </Button>
            <Button variant="ghost" onClick={logout}>
              Sign out
            </Button>
          </div>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto p-3 md:p-5">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
