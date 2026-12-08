import { useState, type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

function textOf(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(textOf).join('')
  if (node && typeof node === 'object' && 'props' in node) {
    return textOf((node as { props: { children?: ReactNode } }).props.children)
  }
  return ''
}

export function CopyButton({ text, label = 'Copy' }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      className="rounded px-2 py-0.5 text-xs text-slate-400 hover:bg-white/10 hover:text-slate-100"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text)
          setCopied(true)
          window.setTimeout(() => setCopied(false), 1500)
        } catch {
          /* clipboard unavailable (e.g. non-secure context) */
        }
      }}
    >
      {copied ? 'Copied' : label}
    </button>
  )
}

/** Renders model output as Markdown. Raw HTML is not rendered (react-markdown default), which prevents injection. */
export function Markdown({ content }: { content: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          pre({ children }) {
            const child = Array.isArray(children) ? children[0] : children
            const className =
              child && typeof child === 'object' && 'props' in child
                ? ((child as { props: { className?: string } }).props.className ?? '')
                : ''
            const language = /language-(\S+)/.exec(className)?.[1] ?? 'code'
            return (
              <div className="my-3 overflow-hidden rounded-md border border-navy-700 bg-navy-950 text-slate-100">
                <div className="flex items-center justify-between border-b border-navy-700 px-3 py-1 text-xs text-slate-400">
                  <span>{language}</span>
                  <CopyButton text={textOf(children).replace(/\n$/, '')} />
                </div>
                <pre className="overflow-x-auto p-3 text-xs leading-relaxed">{children}</pre>
              </div>
            )
          },
          a({ href, children }) {
            return (
              <a href={href} target="_blank" rel="noreferrer noopener">
                {children}
              </a>
            )
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}
