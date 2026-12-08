import { useState, type FormEvent } from 'react'
import { Button, Card, ErrorState, Loading, PageHeader } from '../components/ui'
import { useAuth } from '../hooks/useAuth'
import { usePolling } from '../hooks/usePolling'
import { useTheme } from '../hooks/useTheme'
import { api } from '../services/api'
import type { InferenceSettings } from '../types/api'

const NUMERIC_FIELDS: { key: keyof InferenceSettings; label: string; step: number; min: number; max: number; help: string }[] = [
  { key: 'temperature', label: 'Temperature', step: 0.05, min: 0, max: 2, help: 'Lower is more deterministic.' },
  { key: 'context_window', label: 'Context window (tokens)', step: 256, min: 256, max: 32768, help: 'Larger values need more VRAM/RAM.' },
  { key: 'max_output_tokens', label: 'Max output tokens', step: 64, min: 1, max: 8192, help: 'Upper bound per reply.' },
  { key: 'max_concurrent_requests', label: 'Max concurrent requests', step: 1, min: 1, max: 4, help: 'Keep 1 on a 4 GB GPU.' },
  { key: 'request_timeout_seconds', label: 'Request timeout (s)', step: 10, min: 10, max: 900, help: 'Includes model load time.' },
]

export function Settings() {
  const { can, principal } = useAuth()
  const { theme, toggle } = useTheme()
  const settings = usePolling(() => api<InferenceSettings>('/settings'), 0)
  const [edited, setForm] = useState<InferenceSettings | null>(null)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const isAdmin = can('admin')
  const form = edited ?? settings.data

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!form) return
    setSaving(true)
    setMessage(null)
    setError(null)
    try {
      const updated = await api<InferenceSettings>('/settings', { method: 'PUT', body: form })
      setForm(updated)
      setMessage('Saved.')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="max-w-3xl space-y-4">
      <PageHeader title="Settings" />
      <Card title="Inference parameters">
        {settings.loading && <Loading />}
        {settings.error && <ErrorState error={settings.error} onRetry={settings.refresh} />}
        {form && (
          <form onSubmit={save} className="space-y-3">
            <label className="block text-sm">
              <span className="font-medium">Default model</span>
              <input
                value={form.default_model}
                disabled
                className="mt-1 w-full rounded-md border border-slate-300 bg-slate-100 px-2 py-1.5 dark:border-navy-700 dark:bg-navy-800"
              />
              <span className="text-xs text-slate-500">Change it in Model Manager (Set active).</span>
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              {NUMERIC_FIELDS.map((field) => (
                <label key={field.key} className="block text-sm">
                  <span className="font-medium">{field.label}</span>
                  <input
                    type="number"
                    step={field.step}
                    min={field.min}
                    max={field.max}
                    disabled={!isAdmin}
                    value={form[field.key] as number}
                    onChange={(e) => setForm({ ...form, [field.key]: Number(e.target.value) })}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 dark:border-navy-700 dark:bg-navy-950"
                  />
                  <span className="text-xs text-slate-500">{field.help}</span>
                </label>
              ))}
            </div>
            <label className="block text-sm">
              <span className="font-medium">Default system prompt</span>
              <textarea
                rows={3}
                maxLength={4000}
                disabled={!isAdmin}
                value={form.default_system_prompt}
                onChange={(e) => setForm({ ...form, default_system_prompt: e.target.value })}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white p-2 dark:border-navy-700 dark:bg-navy-950"
              />
            </label>
            {error && <ErrorState error={error} />}
            {message && <p className="text-sm text-emerald-600 dark:text-emerald-400">{message}</p>}
            {isAdmin ? (
              <Button type="submit" variant="primary" disabled={saving}>
                {saving ? 'Saving…' : 'Save'}
              </Button>
            ) : (
              <p className="text-xs text-slate-500">Only keys with the admin scope can change settings.</p>
            )}
          </form>
        )}
      </Card>

      <Card title="Appearance">
        <div className="flex items-center justify-between text-sm">
          <span>Theme: {theme === 'dark' ? 'Dark' : 'Light'}</span>
          <Button onClick={toggle}>Switch to {theme === 'dark' ? 'light' : 'dark'}</Button>
        </div>
      </Card>

      <Card title="Privacy">
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600 dark:text-slate-300">
          <li>All inference runs on the local Ollama runtime. No external/cloud LLM API is configured or used.</li>
          <li>There is no automatic fallback to a cloud provider and no telemetry.</li>
          <li>API keys are stored only as SHA-256 hashes. Logs never contain keys or message content.</li>
        </ul>
      </Card>

      <Card title="Current API key">
        <p className="text-sm">
          {principal?.name} — scopes: {principal?.scopes.join(', ')}
        </p>
      </Card>
    </div>
  )
}
