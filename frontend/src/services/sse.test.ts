import { describe, expect, it } from 'vitest'
import { SseParser } from './sse'

describe('SseParser', () => {
  it('parses complete events', () => {
    const parser = new SseParser()
    const events = parser.push('event: token\ndata: {"content": "Hi"}\n\nevent: completed\ndata: {"content": "Hi"}\n\n')
    expect(events).toEqual([
      { event: 'token', data: { content: 'Hi' } },
      { event: 'completed', data: { content: 'Hi' } },
    ])
  })

  it('buffers events split across chunks, including multi-byte text', () => {
    const parser = new SseParser()
    expect(parser.push('event: token\ndata: {"conte')).toEqual([])
    expect(parser.push('nt": "東京"}\n')).toEqual([])
    expect(parser.push('\n')).toEqual([{ event: 'token', data: { content: '東京' } }])
  })

  it('handles CRLF line endings and default event names', () => {
    const parser = new SseParser()
    expect(parser.push('data: "x"\r\n\r\n')).toEqual([{ event: 'message', data: 'x' }])
  })

  it('ignores blocks without data', () => {
    expect(new SseParser().push(': keep-alive\n\n')).toEqual([])
  })
})
