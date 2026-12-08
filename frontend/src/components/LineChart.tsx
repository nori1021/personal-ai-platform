import { isNumber } from '../lib/format'

export interface Series {
  label: string
  color: string
  values: (number | null)[]
}

/** Minimal dependency-free SVG line chart. Null values break the line instead of being plotted as zero. */
export function LineChart({ series, max, unit = '', height = 140, emptyLabel = 'No data yet' }: {
  series: Series[]
  max?: number
  unit?: string
  height?: number
  emptyLabel?: string
}) {
  const width = 600
  const all = series.flatMap((s) => s.values.filter(isNumber))
  if (all.length === 0) {
    return (
      <div
        className="flex items-center justify-center text-sm text-slate-400 dark:text-slate-500"
        style={{ height }}
      >
        {emptyLabel}
      </div>
    )
  }
  const top = max ?? (Math.max(...all) * 1.1 || 1)
  const count = Math.max(...series.map((s) => s.values.length))
  const x = (i: number) => (count <= 1 ? width : (i / (count - 1)) * width)
  const y = (v: number) => height - (Math.min(v, top) / top) * (height - 8) - 4

  const paths = series.map((s) => {
    let d = ''
    let penDown = false
    s.values.forEach((v, i) => {
      if (!isNumber(v)) {
        penDown = false
        return
      }
      d += `${penDown ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)} `
      penDown = true
    })
    return { ...s, d }
  })

  const latest = (s: Series) => [...s.values].reverse().find(isNumber)

  return (
    <div>
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" className="w-full" style={{ height }}>
        {[0.25, 0.5, 0.75].map((f) => (
          <line
            key={f}
            x1={0}
            x2={width}
            y1={height * f}
            y2={height * f}
            className="stroke-slate-200 dark:stroke-navy-700"
            strokeWidth={1}
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {paths.map((p) => (
          <path key={p.label} d={p.d} fill="none" stroke={p.color} strokeWidth={2} vectorEffect="non-scaling-stroke" />
        ))}
      </svg>
      <div className="mt-1 flex flex-wrap justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
        <div className="flex flex-wrap gap-3">
          {series.map((s) => (
            <span key={s.label} className="flex items-center gap-1">
              <span className="inline-block h-2 w-2 rounded-full" style={{ background: s.color }} />
              {s.label}: {isNumber(latest(s)) ? `${latest(s)!.toFixed(1)}${unit}` : 'Unavailable'}
            </span>
          ))}
        </div>
        <span>
          max scale {top.toFixed(0)}
          {unit}
        </span>
      </div>
    </div>
  )
}
