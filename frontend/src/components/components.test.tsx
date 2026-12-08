import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { COMING_SOON } from '../navigation'
import { ComingSoon } from '../pages/ComingSoon'
import { LineChart } from './LineChart'
import { Markdown } from './Markdown'
import { StatCard } from './ui'

afterEach(cleanup)

describe('UI components', () => {
  it('StatCard shows Unavailable for missing measurements', () => {
    render(<StatCard label="GPU temperature" value="Unavailable" />)
    expect(screen.getByText('Unavailable')).toBeTruthy()
  })

  it('LineChart shows an empty state instead of fake data', () => {
    render(<LineChart series={[{ label: 'GPU', color: '#000', values: [null, null] }]} />)
    expect(screen.getByText('No data yet')).toBeTruthy()
  })

  it('every unimplemented page is labelled Coming Soon', () => {
    expect(COMING_SOON.map((i) => i.label)).toEqual(
      expect.arrayContaining(['Knowledge Base', 'AI Agents', 'PC Assistant', 'Research Agent', 'Task Manager', 'Benchmark', 'Approvals', 'Execution Logs']),
    )
    for (const item of COMING_SOON) {
      const { unmount } = render(<ComingSoon item={item} />)
      expect(screen.getByText('Coming Soon')).toBeTruthy()
      unmount()
    }
  })

  it('Markdown renders code blocks with a copy button and does not render raw HTML', () => {
    const { container } = render(<Markdown content={'```python\nprint(1)\n```\n\n<img src=x onerror=alert(1)>'} />)
    expect(screen.getByText('python')).toBeTruthy()
    expect(screen.getByText('Copy')).toBeTruthy()
    expect(container.querySelector('img')).toBeNull()
  })
})
