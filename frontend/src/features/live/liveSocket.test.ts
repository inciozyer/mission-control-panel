import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { connectLive } from './liveSocket'

class FakeSocket {
  static instances: FakeSocket[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  closed = false
  readonly url: string

  constructor(url: string) {
    this.url = url
    FakeSocket.instances.push(this)
  }

  close() {
    this.closed = true
  }
}

const createSocket = (url: string) => new FakeSocket(url) as unknown as WebSocket

describe('connectLive', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    FakeSocket.instances = []
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('parses messages and passes them on', () => {
    const onMessage = vi.fn()
    connectLive({ onMessage }, { url: 'ws://test/ws/live', createSocket })

    FakeSocket.instances[0].onmessage?.({ data: '{"type":"tracks","tracks":[]}' })

    expect(onMessage).toHaveBeenCalledWith({ type: 'tracks', tracks: [] })
  })

  it('reconnects with exponential backoff and resets after a successful open', () => {
    const onClose = vi.fn()
    connectLive(
      { onMessage: vi.fn(), onClose },
      { url: 'ws://test', createSocket, initialDelayMs: 100, maxDelayMs: 1000 },
    )

    FakeSocket.instances[0].onclose?.({ code: 1006 })
    expect(onClose).toHaveBeenCalledOnce()
    vi.advanceTimersByTime(99)
    expect(FakeSocket.instances).toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(FakeSocket.instances).toHaveLength(2)

    FakeSocket.instances[1].onclose?.({ code: 1006 })
    vi.advanceTimersByTime(199)
    expect(FakeSocket.instances).toHaveLength(2)
    vi.advanceTimersByTime(1)
    expect(FakeSocket.instances).toHaveLength(3)

    FakeSocket.instances[2].onopen?.()
    FakeSocket.instances[2].onclose?.({ code: 1006 })
    vi.advanceTimersByTime(100)
    expect(FakeSocket.instances).toHaveLength(4)
  })

  it('stops reconnecting once closed by the caller', () => {
    const stop = connectLive({ onMessage: vi.fn() }, { url: 'ws://test', createSocket })

    stop()
    FakeSocket.instances[0].onclose?.({ code: 1006 })
    vi.advanceTimersByTime(60_000)

    expect(FakeSocket.instances).toHaveLength(1)
    expect(FakeSocket.instances[0].closed).toBe(true)
  })

  it('stops and reports when the server rejects the token', () => {
    const onUnauthorized = vi.fn()
    const onClose = vi.fn()
    connectLive({ onMessage: vi.fn(), onUnauthorized, onClose }, { url: 'ws://test', createSocket })

    FakeSocket.instances[0].onclose?.({ code: 4401 })
    vi.advanceTimersByTime(60_000)

    expect(onUnauthorized).toHaveBeenCalledOnce()
    expect(onClose).not.toHaveBeenCalled()
    expect(FakeSocket.instances).toHaveLength(1)
  })
})
