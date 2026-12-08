import { LineChart } from '../components/LineChart'
import { Badge, Card, EmptyState, ErrorState, Loading, PageHeader, StatCard } from '../components/ui'
import { usePolling } from '../hooks/usePolling'
import { fmtBytes, fmtMb, fmtNumber, fmtPercent, fmtUsage, UNAVAILABLE } from '../lib/format'
import { api } from '../services/api'
import type { SystemHistory, SystemStatus } from '../types/api'

export function GpuMonitor() {
  const status = usePolling(() => api<SystemStatus>('/system/status'), 2000)
  const history = usePolling(() => api<SystemHistory>('/system/history'), 5000)

  if (status.loading) return <Loading />
  if (!status.data) return <ErrorState error={status.error ?? 'No data'} onRetry={status.refresh} />

  const { system, running_models: running, active_model: activeModel } = status.data
  const gpu = system.gpu
  const points = history.data?.points ?? []
  const inference = history.data?.inference ?? []

  return (
    <div className="space-y-4">
      <PageHeader
        title="GPU Monitor"
        description={`Read from nvidia-smi and psutil every ${history.data?.interval_seconds ?? 5}s. History is kept in memory while the server runs.`}
      />
      {!gpu.available && <ErrorState error={`GPU information unavailable: ${gpu.error ?? 'unknown reason'}`} />}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="GPU" value={gpu.name ?? UNAVAILABLE} />
        <StatCard label="Driver version" value={gpu.driver_version ?? UNAVAILABLE} />
        <StatCard label="CUDA (driver-supported)" value={gpu.cuda_version ?? UNAVAILABLE} />
        <StatCard label="GPU utilization" value={fmtPercent(gpu.utilization_percent)} />
        <StatCard label="VRAM total" value={fmtMb(gpu.memory_total_mb)} />
        <StatCard label="VRAM used" value={fmtMb(gpu.memory_used_mb)} />
        <StatCard label="VRAM available" value={fmtMb(gpu.memory_free_mb)} />
        <StatCard label="Temperature" value={fmtNumber(gpu.temperature_c, 0, ' °C')} />
        <StatCard
          label="Power"
          value={fmtNumber(gpu.power_draw_w, 1, ' W')}
          sub={gpu.power_limit_w ? `limit ${gpu.power_limit_w} W` : 'limit Unavailable'}
        />
        <StatCard label="CPU utilization" value={fmtPercent(system.cpu_percent)} />
        <StatCard label="RAM" value={fmtUsage(system.ram_used_mb, system.ram_total_mb)} />
        <StatCard label="Active model" value={activeModel} />
      </div>

      <Card title="Models in memory (Ollama)">
        {running.length === 0 ? (
          <EmptyState title="No model loaded" />
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-slate-500 dark:text-slate-400">
              <tr>
                <th className="py-1">Model</th>
                <th>Total size</th>
                <th>In VRAM</th>
                <th>Processor</th>
              </tr>
            </thead>
            <tbody>
              {running.map((m) => (
                <tr key={m.name} className="border-t border-slate-100 dark:border-navy-800">
                  <td className="py-1 font-medium">{m.name}</td>
                  <td>{fmtBytes(m.size_bytes)}</td>
                  <td>{fmtBytes(m.size_vram_bytes)}</td>
                  <td>
                    <Badge tone={m.processor === 'GPU' ? 'green' : 'amber'}>{m.processor ?? UNAVAILABLE}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="GPU utilization history">
          <LineChart max={100} unit="%" series={[{ label: 'GPU', color: '#3b82f6', values: points.map((p) => p.gpu_utilization_percent) }]} />
        </Card>
        <Card title="VRAM usage history">
          <LineChart
            max={gpu.memory_total_mb ?? undefined}
            unit=" MB"
            series={[{ label: 'VRAM', color: '#22c55e', values: points.map((p) => p.vram_used_mb) }]}
          />
        </Card>
        <Card title="RAM usage history">
          <LineChart
            max={system.ram_total_mb ?? undefined}
            unit=" MB"
            series={[{ label: 'RAM', color: '#f59e0b', values: points.map((p) => p.ram_used_mb) }]}
          />
        </Card>
        <Card title="Temperature history">
          <LineChart unit=" °C" series={[{ label: 'GPU', color: '#ef4444', values: points.map((p) => p.gpu_temperature_c) }]} />
        </Card>
        <Card title="Inference performance (last 100 completed)" className="lg:col-span-2">
          <LineChart
            unit=" tok/s"
            emptyLabel="No completed inference yet"
            series={[{ label: 'Tokens/s', color: '#a855f7', values: inference.map((p) => p.tokens_per_second) }]}
          />
        </Card>
      </div>
    </div>
  )
}
