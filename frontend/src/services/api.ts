import { SseParser } from './sse'

const KEY_STORAGE = 'pap.apiKey'
const BASE = '/api/v1'

export class ApiError extends Error {
  status: number
  code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

export function getStoredKey(): string | null {
  return localStorage.getItem(KEY_STORAGE)
}

export function storeKey(key: string | null): void {
  if (key) localStorage.setItem(KEY_STORAGE, key)
  else localStorage.removeItem(KEY_STORAGE)
}

function headers(key: string | null, hasBody: boolean): HeadersInit {
  const result: Record<string, string> = {}
  if (key) result.Authorization = `Bearer ${key}`
  if (hasBody) result['Content-Type'] = 'application/json'
  return result
}

async function toApiError(response: Response): Promise<ApiError> {
  try {
    const body = await response.json()
    const error = body?.error
    if (error?.code) return new ApiError(response.status, error.code, error.message ?? response.statusText)
  } catch {
    /* non-JSON error body */
  }
  return new ApiError(response.status, `HTTP_${response.status}`, response.statusText || 'Request failed')
}

async function send(path: string, init: RequestInit, key: string | null): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { ...headers(key, init.body !== undefined), ...(init.headers ?? {}) },
    })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the Personal AI Platform backend. Is it running?')
  }
  if (!response.ok) {
    const error = await toApiError(response)
    if (response.status === 401) window.dispatchEvent(new CustomEvent('pap:unauthorized'))
    throw error
  }
  return response
}

export async function api<T>(path: string, options: { method?: string; body?: unknown; key?: string } = {}): Promise<T> {
  const response = await send(
    path,
    {
      method: options.method ?? 'GET',
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    },
    options.key ?? getStoredKey(),
  )
  return (await response.json()) as T
}

export async function apiText(path: string): Promise<string> {
  const response = await send(path, { method: 'GET' }, getStoredKey())
  return response.text()
}

/** POST a request and dispatch server-sent events until the stream ends. */
export async function apiStream(
  path: string,
  body: unknown,
  onEvent: (event: string, data: unknown) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await send(path, { method: 'POST', body: JSON.stringify(body), signal }, getStoredKey())
  if (!response.body) throw new ApiError(0, 'STREAM_ERROR', 'Streaming is not supported by this browser')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  const parser = new SseParser()
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    for (const event of parser.push(value)) onEvent(event.event, event.data)
  }
}
