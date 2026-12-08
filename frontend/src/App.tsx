import { BrowserRouter, Route, Routes } from 'react-router'
import { Layout } from './components/Layout'
import { EmptyState, Loading } from './components/ui'
import { AuthProvider, useAuth } from './hooks/useAuth'
import { ThemeProvider } from './hooks/useTheme'
import { COMING_SOON } from './navigation'
import { ApiManagement } from './pages/ApiManagement'
import { Chat } from './pages/Chat'
import { ComingSoon } from './pages/ComingSoon'
import { Dashboard } from './pages/Dashboard'
import { GpuMonitor } from './pages/GpuMonitor'
import { Login } from './pages/Login'
import { Models } from './pages/Models'
import { Settings } from './pages/Settings'

function Shell() {
  const { principal, checking } = useAuth()
  if (checking) return <Loading label="Checking API key…" />
  if (!principal) return <Login />
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="chat" element={<Chat />} />
        <Route path="models" element={<Models />} />
        <Route path="gpu" element={<GpuMonitor />} />
        <Route path="api" element={<ApiManagement />} />
        <Route path="settings" element={<Settings />} />
        {COMING_SOON.map((item) => (
          <Route key={item.path} path={item.path.slice(1)} element={<ComingSoon item={item} />} />
        ))}
        <Route path="*" element={<EmptyState title="Page not found" />} />
      </Route>
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <ThemeProvider>
        <AuthProvider>
          <Shell />
        </AuthProvider>
      </ThemeProvider>
    </BrowserRouter>
  )
}
