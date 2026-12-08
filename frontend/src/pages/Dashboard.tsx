import { LineChart } from '../components/LineChart'
import { Badge, Card, EmptyState, ErrorState, Loading, MockBanner, PageHeader, StatCard } from '../components/ui'
import { usePolling } from '../hooks/usePolling'
import {
  fmtDuration,
  fmtMs,
  fmtNumber,
  fmtPercent,
  fmtTime,
  fmtUsage,
  isNumber,
  percentOf,
} from '../lib/format'
import { api } from '../services/api'
import type { SystemHistory, SystemStatus } from '../types/api'

export function Dashboard() {
  const status = usePolling(() => api<SystemStatus>('/system/status'), 3000)
  const history = usePolling(() => api<SystemHistory>('/system/history'), 10000)

  if (status.loading) return <Loading />
  if (!status.data) return <ErrorState error={status.error ?? 'No data'} onRetry={status.refresh} />

  const s = status.data
  const gpu = s.system.gpu
  const vramPercent = percentOf(gpu.memory_used_mb, gpu.memory_total_mb)
  const points = history.data?.points ?? []

  return (
    <div className="space-y-4">
      <PageHeader title="Dashboard" description="Live measurements from this PC. Values that cannot be read show Unavailable." />
      {s.server.mock_mode && <MockBanner />}
      {status.error && <ErrorState error={`Refresh failed: ${status.error.message}`} />}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-5">
        <StatCard label="Server" value="Online" tone="ok" sub={`v${s.server.version} · up ${fmtDuration(s.server.uptime_seconds)}`} />
        <StatCard
          label="Ollama"
          value={s.ollama.connected ? 'Connected' : 'Disconnected'}
          tone={s.ollama.connected ? 'ok' : 'bad'}
          sub={s.ollama.connected ? `v${s.ollama.version}` : s.ollama.error ?? undefined}
        />
        <StatCard
          label="Active model"
          value={s.active_model}
          sub={s.active_model_loaded ? 'Loaded in memory' : 'Not loaded (loads on first request)'}
        />
        <StatCard label="GPU" value={gpu.name ?? 'Unavailable'} sub={gpu.available ? `Driver ${gpu.driver_version ?? '?'}` : gpu.error ?? undefined} />
        <StatCard label="GPU utilization" value={fmtPercent(gpu.utilization_percent)} />
        <StatCard
          label="VRAM"
          value={fmtUsage(gpu.memory_used_mb, gpu.memory_total_mb)}
          sub={isNumber(vramPercent) ? `${vramPercent.toFixed(0)}% used` : undefined}
          tone={isNumber(vramPercent) && vramPercent > 90 ? 'warn' : undefined}
        />
        <StatCard label="GPU temperature" value={fmtNumber(gpu.temperature_c, 0, ' °C')} />
        <StatCard label="CPU" value={fmtPercent(s.system.cpu_percent)} sub={s.system.cpu_count ? `${s.system.cpu_count} logical cores` : undefined} />
        <StatCard
          label="RAM"
          value={fmtUsage(s.system.ram_used_mb, s.system.ram_total_mb)}
          sub={isNumber(s.system.ram_percent) ? `${s.system.ram_percent.toFixed(0)}% used` : undefined}
          tone={isNumber(s.system.ram_percent) && s.system.ram_percent > 90 ? 'warn' : undefined}
        />
        <StatCard label="API requests (24h)" value={fmtNumber(s.stats_24h.api_requests)} sub={`avg duration ${fmtMs(s.stats_24h.avg_api_latency_ms)} (incl. streams)`} />
        <StatCard
          label="Avg response time"
          value={fmtMs(s.stats_24h.avg_inference_time_ms)}
          sub={`${s.stats_24h.completed_inferences} completed inferences (24h)`}
        />
        <StatCard label="Tokens / second" value={fmtNumber(s.stats_24h.avg_tokens_per_second, 1)} sub="avg of completed inferences (24h)" />
        <StatCard label="Active tasks" value={String(s.active_requests)} sub={`${s.queued_requests} queued inference requests`} />
        <StatCard label="Pending approvals" value="Not implemented" sub="Human approval arrives in Phase 3" />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="GPU / CPU utilization (%)">
          <LineChart
            max={100}
            unit="%"
            series={[
              { label: 'GPU', color: '#3b82f6', values: points.map((p) => p.gpu_utilization_percent) },
              { label: 'CPU', color: '#94a3b8', values: points.map((p) => p.cpu_percent) },
            ]}
          />
        </Card>
        <Card title="Memory (MB)">
          <LineChart
            series={[
              { label: 'VRAM used', color: '#22c55e', values: points.map((p) => p.vram_used_mb) },
              { label: 'RAM used', color: '#f59e0b', values: points.map((p) => p.ram_used_mb) },
            ]}
          />
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Loaded models">
          {s.running_models.length === 0 ? (
            <EmptyState title="No model loaded">Ollama loads a model on the first request.</EmptyState>
          ) : (
            <ul className="space-y-2 text-sm">
              {s.running_models.map((m) => (
                <li key={m.name} className="flex items-center justify-between">
                  <span className="font-medium">{m.name}</span>
                  <Badge tone={m.processor === 'GPU' ? 'green' : 'amber'}>{m.processor ?? 'Unknown'}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Recent activity">
          {s.recent_inference.length === 0 ? (
            <EmptyState title="No inference yet">Start a conversation in AI Chat.</EmptyState>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-500 dark:text-slate-400">
                  <tr>
                    <th className="py-1 pr-2">Time</th>
                    <th className="pr-2">Source</th>
                    <th className="pr-2">Model</th>
                    <th className="pr-2">Status</th>
                    <th className="pr-2">Duration</th>
                    <th>Tok/s</th>
                  </tr>
                </thead>
                <tbody>
                  {s.recent_inference.map((r) => (
                    <tr key={r.id} className="border-t border-slate-100 dark:border-navy-800">
                      <td className="py-1 pr-2 whitespace-nowrap">{fmtTime(r.created_at)}</td>
                      <td className="pr-2">{r.source}</td>
                      <td className="pr-2">{r.model}</td>
                      <td className="pr-2">
                        <Badge tone={r.status === 'completed' ? 'green' : r.status === 'cancelled' ? 'slate' : 'red'}>
                          {r.error_code ?? r.status}
                        </Badge>
                      </td>
                      <td className="pr-2">{fmtMs(r.total_time_ms)}</td>
                      <td>{fmtNumber(r.tokens_per_second, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}
