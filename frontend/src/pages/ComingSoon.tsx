import { Badge, Card, PageHeader } from '../components/ui'
import type { NavItem } from '../navigation'

export function ComingSoon({ item }: { item: NavItem }) {
  return (
    <div className="max-w-2xl">
      <PageHeader title={item.label} />
      <Card>
        <div className="flex items-center gap-2">
          <Badge tone="amber">Coming Soon</Badge>
          <span className="text-sm text-slate-500 dark:text-slate-400">Planned for {item.phase}</span>
        </div>
        <p className="mt-3 text-sm">{item.description}</p>
        <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">This feature is not implemented yet.</p>
      </Card>
    </div>
  )
}
