import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { CopyButton, Markdown } from '../components/Markdown'
import { Badge, Button, EmptyState, ErrorState, Loading } from '../components/ui'
import { cx } from '../lib/cx'
import { useAuth } from '../hooks/useAuth'
import { usePolling } from '../hooks/usePolling'
import { fmtMs, fmtNumber } from '../lib/format'
import { api, apiStream, apiText, ApiError } from '../services/api'
import type { ConversationDetail, ConversationSummary, InferenceMetrics, Message, ModelsResponse } from '../types/api'

const STREAMING_ID = '__streaming__'
const PENDING_USER_ID = '__pending_user__'

function placeholder(role: 'user' | 'assistant', content: string, model: string | null): Message {
  return {
    id: role === 'user' ? PENDING_USER_ID : STREAMING_ID,
    role,
    content,
    status: role === 'user' ? 'completed' : 'streaming',
    model,
    metrics: null,
    is_mock: false,
    created_at: new Date().toISOString(),
  }
}

function MetricsLine({ message }: { message: Message }) {
  const m: InferenceMetrics | null = message.metrics
  const parts: string[] = []
  if (message.model) parts.push(message.model)
  if (m?.total_time_ms != null) parts.push(`${fmtMs(m.total_time_ms)} total`)
  if (m?.time_to_first_token_ms != null) parts.push(`first token ${fmtMs(m.time_to_first_token_ms)}`)
  if (m?.input_tokens != null) parts.push(`in ${m.input_tokens} tok`)
  if (m?.output_tokens != null) parts.push(`out ${m.output_tokens} tok`)
  if (m?.tokens_per_second != null) parts.push(`${fmtNumber(m.tokens_per_second, 1)} tok/s`)
  if (m?.processor) parts.push(`processed on ${m.processor}`)
  return (
    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400">
      {message.is_mock && <Badge tone="amber">MOCK — not a real LLM response</Badge>}
      {message.status === 'cancelled' && <Badge>Stopped</Badge>}
      {message.status === 'error' && <Badge tone="red">Error</Badge>}
      <span>{parts.join(' · ')}</span>
    </div>
  )
}

function MessageBubble({ message, isLast, canRegenerate, onRegenerate }: {
  message: Message
  isLast: boolean
  canRegenerate: boolean
  onRegenerate: () => void
}) {
  if (message.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-lg bg-blue-600 px-3 py-2 text-sm whitespace-pre-wrap text-white">
          {message.content}
        </div>
      </div>
    )
  }
  const error = message.metrics?.error
  return (
    <div className="max-w-full">
      <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 dark:border-navy-700 dark:bg-navy-900">
        {message.content ? (
          <Markdown content={message.content} />
        ) : message.status === 'streaming' ? (
          <span className="text-sm text-slate-400">Generating…</span>
        ) : null}
        {message.status === 'streaming' && message.content && (
          <span className="ml-0.5 inline-block h-3 w-1.5 animate-pulse bg-blue-500 align-middle" />
        )}
        {error && <ErrorState error={`${error.code}: ${error.message}`} />}
      </div>
      {message.status !== 'streaming' && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <MetricsLine message={message} />
          <div className="flex gap-1">
            {message.content && (
              <span className="rounded bg-navy-800">
                <CopyButton text={message.content} />
              </span>
            )}
            {isLast && canRegenerate && (
              <Button variant="ghost" className="px-2 py-0.5 text-xs" onClick={onRegenerate}>
                Regenerate
              </Button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

async function download(path: string, filename: string) {
  const text = await apiText(path)
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export function Chat() {
  const { can } = useAuth()
  const canChat = can('chat')
  const list = usePolling(() => api<ConversationSummary[]>('/conversations'), 0)
  const models = usePolling(() => api<ModelsResponse>('/models'), 0)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [detail, setDetail] = useState<ConversationDetail | null>(null)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [input, setInput] = useState('')
  const [draftModel, setDraftModel] = useState<string>('')
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showSystem, setShowSystem] = useState(false)
  const [systemDraft, setSystemDraft] = useState('')
  const [showList, setShowList] = useState(false)
  const requestIdRef = useRef<string | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)

  const loadDetail = useCallback(async (id: string) => {
    setLoadingDetail(true)
    setDetailError(null)
    try {
      const data = await api<ConversationDetail>(`/conversations/${id}`)
      setDetail(data)
      setSystemDraft(data.system_prompt ?? '')
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoadingDetail(false)
    }
  }, [])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight })
  }, [detail])

  function select(id: string | null) {
    if (streaming) return
    setSelectedId(id)
    setShowList(false)
    setError(null)
    if (id) void loadDetail(id)
    else {
      setDetail(null)
      setSystemDraft('')
    }
  }

  function patchMessages(update: (messages: Message[]) => Message[]) {
    setDetail((d) => (d ? { ...d, messages: update(d.messages) } : d))
  }

  function patchStreaming(update: (m: Message) => Message) {
    patchMessages((messages) => messages.map((m) => (m.id === STREAMING_ID ? update(m) : m)))
  }

  async function runStream(conversationId: string, path: string, body: unknown) {
    const controller = new AbortController()
    abortRef.current = controller
    requestIdRef.current = null
    setStreaming(true)
    setError(null)
    try {
      await apiStream(
        path,
        body,
        (event, raw) => {
          const data = raw as Record<string, unknown>
          if (event === 'user_message') {
            patchMessages((ms) => ms.map((m) => (m.id === PENDING_USER_ID ? (data as unknown as Message) : m)))
          } else if (event === 'start') {
            requestIdRef.current = data.request_id as string
            patchStreaming((m) => ({ ...m, model: data.model as string, is_mock: Boolean(data.is_mock) }))
          } else if (event === 'token') {
            patchStreaming((m) => ({ ...m, content: m.content + (data.content as string) }))
          } else if (event === 'completed' || event === 'cancelled') {
            patchStreaming((m) => ({ ...m, status: event, metrics: data.metrics as InferenceMetrics }))
          } else if (event === 'error') {
            patchStreaming((m) => ({
              ...m,
              status: 'error',
              metrics: { ...(data.metrics as InferenceMetrics), error: { code: data.code as string, message: data.message as string } },
            }))
          }
        },
        controller.signal,
      )
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        patchStreaming((m) => ({ ...m, status: 'cancelled' }))
      } else {
        const message = err instanceof ApiError ? `${err.code}: ${err.message}` : String(err)
        setError(message)
        patchMessages((ms) => ms.filter((m) => m.id !== STREAMING_ID))
      }
    } finally {
      abortRef.current = null
      requestIdRef.current = null
      setStreaming(false)
      await Promise.all([loadDetail(conversationId), list.refresh()])
    }
  }

  async function send() {
    const text = input.trim()
    if (!text || streaming) return
    let conversation = detail
    try {
      if (!conversation) {
        conversation = await api<ConversationDetail>('/conversations', {
          method: 'POST',
          body: { model: draftModel || null, system_prompt: systemDraft || null },
        })
        setSelectedId(conversation.id)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      return
    }
    setInput('')
    setDetail({
      ...conversation,
      messages: [...conversation.messages, placeholder('user', text, null), placeholder('assistant', '', conversation.model)],
    })
    await runStream(conversation.id, `/conversations/${conversation.id}/messages`, { content: text })
  }

  async function regenerate() {
    if (!detail || streaming) return
    const lastUser = detail.messages.map((m) => m.role).lastIndexOf('user')
    setDetail({ ...detail, messages: [...detail.messages.slice(0, lastUser + 1), placeholder('assistant', '', detail.model)] })
    await runStream(detail.id, `/conversations/${detail.id}/regenerate`, {})
  }

  async function stop() {
    const requestId = requestIdRef.current
    if (requestId) {
      try {
        await api(`/chat/requests/${requestId}/cancel`, { method: 'POST' })
        return
      } catch {
        /* fall back to aborting the connection */
      }
    }
    abortRef.current?.abort()
  }

  async function updateConversation(changes: Record<string, unknown>) {
    if (!detail) return
    try {
      const updated = await api<ConversationDetail>(`/conversations/${detail.id}`, { method: 'PATCH', body: changes })
      setDetail(updated)
      await list.refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  async function remove() {
    if (!detail || !window.confirm(`Delete "${detail.title}"?`)) return
    try {
      await api(`/conversations/${detail.id}`, { method: 'DELETE' })
      select(null)
      await list.refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void send()
    }
  }

  const installed = models.data?.installed.map((m) => m.name) ?? []
  const activeModel = models.data?.active_model
  const currentModel = detail ? detail.model ?? '' : draftModel
  const messages = detail?.messages ?? []
  const lastAssistant = [...messages].reverse().find((m) => m.role === 'assistant')

  const conversationList = (
    <div className="flex h-full flex-col">
      <Button variant="primary" className="m-2" onClick={() => select(null)} disabled={streaming}>
        + New chat
      </Button>
      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
        {list.loading && <Loading />}
        {list.error && <ErrorState error={list.error} onRetry={list.refresh} />}
        {list.data?.length === 0 && <p className="p-2 text-xs text-slate-500">No conversations yet.</p>}
        {list.data?.map((c) => (
          <button
            key={c.id}
            type="button"
            onClick={() => select(c.id)}
            className={cx(
              'mb-1 block w-full truncate rounded-md px-2 py-1.5 text-left text-sm',
              c.id === selectedId
                ? 'bg-blue-600/10 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300'
                : 'hover:bg-slate-100 dark:hover:bg-navy-800',
            )}
            title={c.title}
          >
            {c.title}
          </button>
        ))}
      </div>
    </div>
  )

  return (
    <div className="-m-3 flex h-[calc(100%+1.5rem)] md:-m-5 md:h-[calc(100%+2.5rem)]">
      <aside className="hidden w-60 shrink-0 border-r border-slate-200 bg-white md:block dark:border-navy-700 dark:bg-navy-900">
        {conversationList}
      </aside>

      <section className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white px-3 py-2 dark:border-navy-700 dark:bg-navy-900">
          <Button variant="ghost" className="md:hidden" onClick={() => setShowList((v) => !v)}>
            Chats
          </Button>
          <h1 className="min-w-0 flex-1 truncate text-sm font-semibold">{detail?.title ?? 'New chat'}</h1>
          <select
            aria-label="Model"
            value={currentModel}
            disabled={streaming}
            onChange={(e) => (detail ? void updateConversation({ model: e.target.value || null }) : setDraftModel(e.target.value))}
            className="rounded-md border border-slate-300 bg-white px-2 py-1 text-sm dark:border-navy-700 dark:bg-navy-950"
          >
            <option value="">Default ({activeModel ?? '…'})</option>
            {installed.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
          <Button variant="ghost" onClick={() => setShowSystem((v) => !v)}>
            System prompt
          </Button>
          {detail && (
            <>
              <Button
                variant="ghost"
                onClick={() => {
                  const title = window.prompt('Conversation title', detail.title)
                  if (title?.trim()) void updateConversation({ title: title.trim() })
                }}
              >
                Rename
              </Button>
              <Button variant="ghost" onClick={() => void download(`/conversations/${detail.id}/export?format=markdown`, `${detail.title}.md`)}>
                Export MD
              </Button>
              <Button variant="ghost" onClick={() => void download(`/conversations/${detail.id}/export?format=json`, `${detail.title}.json`)}>
                JSON
              </Button>
              <Button variant="ghost" className="text-red-600 dark:text-red-400" onClick={remove} disabled={streaming}>
                Delete
              </Button>
            </>
          )}
        </div>

        {showList && (
          <div className="max-h-72 border-b border-slate-200 bg-white md:hidden dark:border-navy-700 dark:bg-navy-900">
            {conversationList}
          </div>
        )}

        {showSystem && (
          <div className="border-b border-slate-200 bg-slate-50 p-3 dark:border-navy-700 dark:bg-navy-950">
            <textarea
              value={systemDraft}
              onChange={(e) => setSystemDraft(e.target.value)}
              rows={3}
              maxLength={4000}
              placeholder="Optional system prompt for this conversation (falls back to the default in Settings)."
              className="w-full rounded-md border border-slate-300 bg-white p-2 text-sm dark:border-navy-700 dark:bg-navy-900"
            />
            {detail && (
              <Button className="mt-2" onClick={() => void updateConversation({ system_prompt: systemDraft })}>
                Save system prompt
              </Button>
            )}
          </div>
        )}

        <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto p-3 md:p-5">
          <div className="mx-auto max-w-3xl space-y-4">
            {loadingDetail && !detail && <Loading />}
            {detailError && <ErrorState error={detailError} onRetry={() => selectedId && loadDetail(selectedId)} />}
            {messages.length === 0 && !loadingDetail && (
              <EmptyState title="Start a conversation">
                Runs locally on {currentModel || activeModel || 'the active model'} via Ollama. Japanese and English are supported.
              </EmptyState>
            )}
            {messages.map((m) => (
              <MessageBubble
                key={m.id}
                message={m}
                isLast={m === lastAssistant}
                canRegenerate={canChat && !streaming}
                onRegenerate={regenerate}
              />
            ))}
          </div>
        </div>

        <div className="border-t border-slate-200 bg-white p-3 dark:border-navy-700 dark:bg-navy-900">
          <div className="mx-auto max-w-3xl">
            {error && (
              <div className="mb-2">
                <ErrorState error={error} />
              </div>
            )}
            {!canChat && <p className="mb-2 text-xs text-slate-500">This API key cannot send messages (missing &quot;chat&quot; scope).</p>}
            <div className="flex items-end gap-2">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={onKeyDown}
                rows={2}
                maxLength={32000}
                placeholder="Message (Enter to send, Shift+Enter for a new line)"
                disabled={!canChat}
                className="max-h-48 min-h-[2.75rem] flex-1 resize-y rounded-md border border-slate-300 bg-white p-2 text-sm dark:border-navy-700 dark:bg-navy-950"
              />
              {streaming ? (
                <Button variant="danger" onClick={stop}>
                  Stop
                </Button>
              ) : (
                <Button variant="primary" onClick={() => void send()} disabled={!input.trim() || !canChat}>
                  Send
                </Button>
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
