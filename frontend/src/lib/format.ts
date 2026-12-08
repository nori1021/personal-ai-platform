export const UNAVAILABLE = 'Unavailable'

type Maybe = number | null | undefined

export function isNumber(value: Maybe): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

export function fmtNumber(value: Maybe, digits = 0, unit = ''): string {
  if (!isNumber(value)) return UNAVAILABLE
  return `${value.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits })}${unit}`
}

export function fmtPercent(value: Maybe, digits = 0): string {
  return fmtNumber(value, digits, '%')
}

export function fmtMb(value: Maybe): string {
  if (!isNumber(value)) return UNAVAILABLE
  return value >= 1024 ? `${(value / 1024).toFixed(2)} GB` : `${value.toFixed(0)} MB`
}

export function fmtBytes(value: Maybe): string {
  if (!isNumber(value)) return UNAVAILABLE
  return fmtMb(value / (1024 * 1024))
}

export function fmtMs(value: Maybe): string {
  if (!isNumber(value)) return UNAVAILABLE
  return value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${value.toFixed(0)} ms`
}

export function fmtUsage(used: Maybe, total: Maybe): string {
  if (!isNumber(used) || !isNumber(total)) return UNAVAILABLE
  return `${fmtMb(used)} / ${fmtMb(total)}`
}

export function percentOf(used: Maybe, total: Maybe): number | null {
  if (!isNumber(used) || !isNumber(total) || total <= 0) return null
  return (used / total) * 100
}

export function fmtDuration(seconds: Maybe): string {
  if (!isNumber(seconds)) return UNAVAILABLE
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  return h ? `${h}h ${m}m` : m ? `${m}m ${s}s` : `${s}s`
}

export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return UNAVAILABLE
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? UNAVAILABLE : date.toLocaleString()
}
