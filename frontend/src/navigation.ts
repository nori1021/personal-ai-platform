export interface NavItem {
  label: string
  path: string
  /** Set for pages that are not implemented yet; shown as "Coming Soon". */
  phase?: string
  description?: string
}

export const NAV_SECTIONS: { title: string; items: NavItem[] }[] = [
  { title: 'Overview', items: [{ label: 'Dashboard', path: '/' }] },
  {
    title: 'AI Applications',
    items: [
      { label: 'AI Chat', path: '/chat' },
      {
        label: 'Knowledge Base',
        path: '/knowledge',
        phase: 'Phase 2',
        description: 'Document upload, local embeddings and RAG answers with source references.',
      },
      {
        label: 'AI Agents',
        path: '/agents',
        phase: 'Phase 3',
        description: 'Tool registry, multi-step agent orchestration and structured output validation.',
      },
      {
        label: 'PC Assistant',
        path: '/pc-assistant',
        phase: 'Phase 3',
        description: 'Natural-language PC information and safe, approval-gated operations.',
      },
      {
        label: 'Research Agent',
        path: '/research',
        phase: 'Phase 4',
        description: 'RSS / allowed web sources, summaries and Markdown reports.',
      },
    ],
  },
  {
    title: 'System',
    items: [
      { label: 'Model Manager', path: '/models' },
      {
        label: 'Task Manager',
        path: '/tasks',
        phase: 'Phase 3',
        description: 'Agent task status, cancellation and execution steps.',
      },
      { label: 'GPU Monitor', path: '/gpu' },
      {
        label: 'Benchmark',
        path: '/benchmark',
        phase: 'Phase 5',
        description: 'Evaluation datasets and model comparison.',
      },
      { label: 'API Management', path: '/api' },
    ],
  },
  {
    title: 'Administration',
    items: [
      {
        label: 'Approvals',
        path: '/approvals',
        phase: 'Phase 3',
        description: 'Human-in-the-loop approval of risky agent actions.',
      },
      {
        label: 'Execution Logs',
        path: '/logs',
        phase: 'Phase 3',
        description: 'Agent and tool execution history. (Request/audit logs are already available via GET /api/v1/logs.)',
      },
      { label: 'Settings', path: '/settings' },
    ],
  },
]

export const COMING_SOON = NAV_SECTIONS.flatMap((s) => s.items).filter((i) => i.phase)
