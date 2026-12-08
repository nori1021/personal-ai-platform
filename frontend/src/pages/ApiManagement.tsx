import { useState, type FormEvent } from 'react'
import { CopyButton } from '../components/Markdown'
import { Badge, Button, Card, EmptyState, ErrorState, Loading, PageHeader } from '../components/ui'
import { useAuth } from '../hooks/useAuth'
import { usePolling } from '../hooks/usePolling'
import { fmtTime } from '../lib/format'
import { api } from '../services/api'
import type { ApiKeyInfo } from '../types/api'

const SCOPES = ['read', 'chat', 'models', 'admin']

const EXAMPLE = `curl http://127.0.0.1:8000/api/v1/chat \\
  -H "Authorization: Bearer $PAP_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"messages":[{"role":"user","content":"Hello"}]}'`

export function ApiManagement() {
  const { can } = useAuth()
  const isAdmin = can('admin')
  const keys = usePolling(() => (isAdmin ? api<ApiKeyInfo[]>('/api-keys') : Promise.resolve([])), 0)
  const [name, setName] = useState('')
  const [scopes, setScopes] = useState<string[]>(['chat'])
  const [created, setCreated] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function create(event: FormEvent) {
    event.preventDefault()
    setError(null)
    try {
      const result = await api<ApiKeyInfo & { key: string }>('/api-keys', { method: 'POST', body: { name, scopes } })
      setCreated(result.key)
      setName('')
      await keys.refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function revoke(key: ApiKeyInfo) {
    if (!window.confirm(`Revoke "${key.name}"? Applications using it will stop working.`)) return
    try {
      await api(`/api-keys/${key.id}/revoke`, { method: 'POST' })
      await keys.refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  return (
    <div className="max-w-4xl space-y-4">
      <PageHeader
        title="API Management"
        description={
          <>
            REST API at <code>/api/v1</code>. Interactive documentation:{' '}
            <a className="text-blue-600 underline dark:text-blue-400" href="/docs" target="_blank" rel="noreferrer">
              Swagger UI
            </a>
          </>
        }
      />
      <Card title="Example">
        <pre className="overflow-x-auto rounded-md bg-navy-950 p-3 text-xs text-slate-100">{EXAMPLE}</pre>
        <p className="mt-2 text-xs text-slate-500">
          Add <code>&quot;stream&quot;: true</code> to receive server-sent events (start, token, completed / cancelled / error).
        </p>
      </Card>

      {!isAdmin ? (
        <Card>
          <p className="text-sm text-slate-500">Managing API keys requires the admin scope.</p>
        </Card>
      ) : (
        <>
          <Card title="Create API key">
            <form onSubmit={create} className="space-y-3">
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Name, e.g. my-python-script"
                maxLength={100}
                className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm dark:border-navy-700 dark:bg-navy-950"
              />
              <div className="flex flex-wrap gap-4 text-sm">
                {SCOPES.map((scope) => (
                  <label key={scope} className="flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={scopes.includes(scope)}
                      onChange={(e) => setScopes(e.target.checked ? [...scopes, scope] : scopes.filter((s) => s !== scope))}
                    />
                    {scope}
                  </label>
                ))}
              </div>
              <Button type="submit" variant="primary" disabled={!name.trim() || scopes.length === 0}>
                Create
              </Button>
            </form>
            {created && (
              <div className="mt-3 rounded-md border border-amber-400 bg-amber-50 p-3 text-sm dark:border-amber-500/50 dark:bg-amber-500/10">
                <p className="font-medium">Copy this key now — it will not be shown again.</p>
                <div className="mt-1 flex items-center gap-2 rounded bg-navy-950 p-2 font-mono text-xs break-all text-slate-100">
                  <span className="flex-1">{created}</span>
                  <CopyButton text={created} />
                </div>
              </div>
            )}
            {error && (
              <div className="mt-3">
                <ErrorState error={error} />
              </div>
            )}
          </Card>

          <Card title="API keys">
            {keys.loading && <Loading />}
            {keys.error && <ErrorState error={keys.error} onRetry={keys.refresh} />}
            {keys.data?.length === 0 && <EmptyState title="No API keys" />}
            {keys.data && keys.data.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-xs text-slate-500 dark:text-slate-400">
                    <tr>
                      <th className="py-1 pr-3">Name</th>
                      <th className="pr-3">Prefix</th>
                      <th className="pr-3">Scopes</th>
                      <th className="pr-3">Created</th>
                      <th className="pr-3">Last used</th>
                      <th className="pr-3">State</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {keys.data.map((k) => (
                      <tr key={k.id} className="border-t border-slate-100 dark:border-navy-800">
                        <td className="py-2 pr-3 font-medium">{k.name}</td>
                        <td className="pr-3 font-mono text-xs">{k.prefix}…</td>
                        <td className="pr-3">{k.scopes.join(', ')}</td>
                        <td className="pr-3 text-xs">{fmtTime(k.created_at)}</td>
                        <td className="pr-3 text-xs">{k.last_used_at ? fmtTime(k.last_used_at) : 'Never'}</td>
                        <td className="pr-3">{k.revoked_at ? <Badge tone="red">Revoked</Badge> : <Badge tone="green">Active</Badge>}</td>
                        <td className="text-right">
                          {!k.revoked_at && (
                            <Button variant="danger" onClick={() => revoke(k)}>
                              Revoke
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
        </>
      )}
    </div>
  )
}
