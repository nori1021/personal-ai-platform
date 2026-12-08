import { useState, type FormEvent } from 'react'
import { Button, ErrorState } from '../components/ui'
import { useAuth } from '../hooks/useAuth'

export function Login() {
  const { login } = useAuth()
  const [key, setKey] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(key.trim())
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-full items-center justify-center p-4">
      <form
        onSubmit={submit}
        className="w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 dark:border-navy-700 dark:bg-navy-900"
      >
        <h1 className="text-lg font-semibold">Personal AI Platform</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Enter an API key. <code>scripts/setup.ps1</code> prints an admin key the first time it runs; you can create
          another with <code>python -m app.cli create-key --name admin</code> in <code>backend/</code>.
        </p>
        <label className="mt-4 block text-sm font-medium" htmlFor="api-key">
          API key
        </label>
        <input
          id="api-key"
          type="password"
          autoComplete="off"
          value={key}
          onChange={(e) => setKey(e.target.value)}
          placeholder="pap_…"
          className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-navy-700 dark:bg-navy-950"
        />
        {error && (
          <div className="mt-3">
            <ErrorState error={error} />
          </div>
        )}
        <Button type="submit" variant="primary" className="mt-4 w-full" disabled={busy || !key.trim()}>
          {busy ? 'Checking…' : 'Sign in'}
        </Button>
        <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
          The key is kept in this browser&apos;s local storage and sent only to this local server.
        </p>
      </form>
    </div>
  )
}
