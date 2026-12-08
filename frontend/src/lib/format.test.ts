import { describe, expect, it } from 'vitest'
import { fmtBytes, fmtDuration, fmtMb, fmtMs, fmtNumber, fmtPercent, fmtUsage, percentOf, UNAVAILABLE } from './format'

describe('format helpers', () => {
  it('never turn missing values into numbers', () => {
    for (const value of [null, undefined, Number.NaN]) {
      expect(fmtNumber(value)).toBe(UNAVAILABLE)
      expect(fmtPercent(value)).toBe(UNAVAILABLE)
      expect(fmtMb(value)).toBe(UNAVAILABLE)
      expect(fmtMs(value)).toBe(UNAVAILABLE)
    }
    expect(fmtUsage(100, null)).toBe(UNAVAILABLE)
    expect(percentOf(1, 0)).toBeNull()
  })

  it('formats real values', () => {
    expect(fmtPercent(31)).toBe('31%')
    expect(fmtMb(483)).toBe('483 MB')
    expect(fmtMb(4096)).toBe('4.00 GB')
    expect(fmtBytes(1_108_565_032)).toBe('1.03 GB')
    expect(fmtMs(163.4)).toBe('163 ms')
    expect(fmtMs(92656)).toBe('92.66 s')
    expect(fmtUsage(483, 4096)).toBe('483 MB / 4.00 GB')
    expect(fmtDuration(3725)).toBe('1h 2m')
    expect(percentOf(1024, 4096)).toBe(25)
  })
})
