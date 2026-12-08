import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { Badge, Button, Card, EmptyState, ErrorState, Loading, MockBanner, PageHeader } from '../components/ui'
import { useAuth } from '../hooks/useAuth'
import { usePolling } from '../hooks/usePolling'
import { fmtBytes, fmtTime } from '../lib/format'
import { api } from '../services/api'
import type { ModelsResponse, PullState } from '../types/api'

function PullRow({ pull, onCancel }: { pull: PullState; onCancel: () => void }) {
  const failed = pull.status === 'failed' || pull.status === 'cancelled'
  return (
    <li className="text-sm">
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium">{pull.model}</span>
        <span className="flex items-center gap-2">
          <Badge tone={pull.status === 'success' ? 'green' : failed ? 'red' : 'blue'}>{pull.status}</Badge>
          {!pull.done && (
            <Button variant="ghost" onClick={onCancel}>
              Cancel
            </Button>
          )}
        </span>
      </div>
      {pull.percent !== null && !pull.done && (
        <div className="mt-1 h-2 overflow-hidden rounded bg-slate-200 dark:bg-navy-800">
          <div className="h-full bg-blue-600" style={{ width: `${pull.percent}%` }} />
        </div>
      )}
      {pull.percent !== null && !pull.done && (
        <div className="mt-0.5 text-xs text-slate-500">
          {fmtBytes(pull.completed)} / {fmtBytes(pull.total)} ({pull.percent.toFixed(1)}%)
        </div>
      )}
      {pull.error && <div className="mt-1 text-xs text-red-600 dark:text-red-400">{pull.error}</div>}
    </li>
  )
}

export function Models() {
  const { can } = useAuth()
  const models = usePolling(() => api<ModelsResponse>('/models'), 3000)
  const [busy, setBusy] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [customModel, setCustomModel] = useState('')
  const canManage = can('models')

  async function run(label: string, action: () => Promise<unknown>) {
    setBusy(label)
    setActionError(null)
    try {
      await action()
      await models.refresh()
    } catch (err) {
      setActionError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(null)
    }
  }

  function pull(model: string) {
    const ok = window.confirm(
      `Download "${model}" with Ollama?\n\nModel files can be several GB. ` +
        'The download needs an internet connection and free disk space.',
    )
    if (ok) void run(`pull:${model}`, () => api('/models/pull', { method: 'POST', body: { model } }))
  }

  function submitCustom(event: FormEvent) {
    event.preventDefault()
    if (customModel.trim()) pull(customModel.trim())
    setCustomModel('')
  }

  if (models.loading) return <Loading />
  if (!models.data) return <ErrorState error={models.error ?? 'No data'} onRetry={models.refresh} />

  const data = models.data
  const pulls = [...data.pulls].reverse()
  const downloading = new Set(data.pulls.filter((p) => !p.done).map((p) => p.model))

  return (
    <div className="space-y-4">
      <PageHeader
        title="Model Manager"
        description={
          <>
            Local models served by {data.provider}. Inference parameters are configured in{' '}
            <Link className="text-blue-600 underline dark:text-blue-400" to="/settings">
              Settings
            </Link>
            .
          </>
        }
      />
      {data.is_mock && <MockBanner />}
      {models.error && <ErrorState error={`Refresh failed: ${models.error.message}`} />}
      {actionError && <ErrorState error={actionError} />}
      {!data.active_model_installed && (
        <ErrorState error={`The active model "${data.active_model}" is not installed. Download it below or activate another model.`} />
      )}
      {!canManage && (
        <p className="text-sm text-slate-500">This API key is read-only for models (missing &quot;models&quot; scope).</p>
      )}

      <Card title={`Installed models (${data.installed.length})`}>
        {data.installed.length === 0 ? (
          <EmptyState title="No models installed">Download one from the recommended list below.</EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-500 dark:text-slate-400">
                <tr>
                  <th className="py-1 pr-3">Model</th>
                  <th className="pr-3">Size</th>
                  <th className="pr-3">Parameters</th>
                  <th className="pr-3">Quantization</th>
                  <th className="pr-3">Modified</th>
                  <th className="pr-3">State</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.installed.map((m) => (
                  <tr key={m.name} className="border-t border-slate-100 align-middle dark:border-navy-800">
                    <td className="py-2 pr-3 font-medium">{m.name}</td>
                    <td className="pr-3">{fmtBytes(m.size_bytes)}</td>
                    <td className="pr-3">{m.parameter_size ?? 'Unavailable'}</td>
                    <td className="pr-3">{m.quantization ?? 'Unavailable'}</td>
                    <td className="pr-3 text-xs whitespace-nowrap">{fmtTime(m.modified_at)}</td>
                    <td className="space-x-1 pr-3 whitespace-nowrap">
                      {m.is_active && <Badge tone="blue">Active</Badge>}
                      {m.loaded && <Badge tone="green">Loaded</Badge>}
                    </td>
                    <td className="space-x-1 py-1 text-right whitespace-nowrap">
                      {canManage && !m.is_active && (
                        <Button
                          disabled={!!busy}
                          onClick={() => run(`active:${m.name}`, () => api('/models/active', { method: 'PUT', body: { model: m.name } }))}
                        >
                          Set active
                        </Button>
                      )}
                      {canManage &&
                        (m.loaded ? (
                          <Button
                            disabled={!!busy}
                            onClick={() => run(`unload:${m.name}`, () => api('/models/unload', { method: 'POST', body: { model: m.name } }))}
                          >
                            {busy === `unload:${m.name}` ? 'Unloading…' : 'Unload'}
                          </Button>
                        ) : (
                          <Button
                            disabled={!!busy}
                            onClick={() => run(`load:${m.name}`, () => api('/models/load', { method: 'POST', body: { model: m.name } }))}
                          >
                            {busy === `load:${m.name}` ? 'Loading…' : 'Load'}
                          </Button>
                        ))}
                      {canManage && (
                        <Button
                          variant="danger"
                          disabled={!!busy}
                          onClick={() => {
                            if (window.confirm(`Delete ${m.name} from disk?`)) {
                              void run(`delete:${m.name}`, () => api(`/models/${encodeURIComponent(m.name)}`, { method: 'DELETE' }))
                            }
                          }}
                        >
                          Delete
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Recommended for 4 GB VRAM">
          <ul className="divide-y divide-slate-100 text-sm dark:divide-navy-800">
            {data.catalog.map((c) => (
              <li key={c.name} className="flex items-center justify-between gap-2 py-2">
                <div>
                  <div className="font-medium">
                    {c.name} {c.default && <Badge tone="blue">default</Badge>}
                  </div>
                  <div className="text-xs text-slate-500 dark:text-slate-400">{c.purpose}</div>
                </div>
                {c.installed ? (
                  <Badge tone="green">Installed</Badge>
                ) : downloading.has(c.name) ? (
                  <Badge tone="blue">Downloading…</Badge>
                ) : (
                  canManage && (
                    <Button disabled={!!busy} onClick={() => pull(c.name)}>
                      Download
                    </Button>
                  )
                )}
              </li>
            ))}
          </ul>
          {canManage && (
            <form onSubmit={submitCustom} className="mt-3 flex gap-2">
              <input
                value={customModel}
                onChange={(e) => setCustomModel(e.target.value)}
                placeholder="Other Ollama model tag, e.g. phi3:mini"
                className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm dark:border-navy-700 dark:bg-navy-950"
              />
              <Button type="submit" disabled={!customModel.trim()}>
                Download
              </Button>
            </form>
          )}
        </Card>
        <Card title="Downloads">
          {pulls.length === 0 ? (
            <EmptyState title="No downloads in this session" />
          ) : (
            <ul className="space-y-3">
              {pulls.map((p) => (
                <PullRow
                  key={p.model}
                  pull={p}
                  onCancel={() => run(`cancel:${p.model}`, () => api('/models/pulls/cancel', { method: 'POST', body: { model: p.model } }))}
                />
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  )
}
