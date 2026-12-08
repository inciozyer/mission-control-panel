import type { LiveMessage } from '../tracks/types'

export interface LiveSocketHandlers {
  onMessage: (message: LiveMessage) => void
  onOpen?: () => void
  onClose?: () => void
  /** The server refused the token; reconnecting would not help. */
  onUnauthorized?: () => void
}

/** Close code the backend uses for a missing, invalid or expired token. */
export const CLOSE_UNAUTHORIZED = 4401

export interface LiveSocketOptions {
  url: string
  /** First reconnect delay; doubles on each failure up to ``maxDelayMs``. */
  initialDelayMs?: number
  maxDelayMs?: number
  createSocket?: (url: string) => WebSocket
}

export function liveUrl(token: string): string {
  const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
  // Browsers cannot send headers on a WebSocket, so the token goes in the query string.
  return `${protocol}://${window.location.host}/ws/live?token=${encodeURIComponent(token)}`
}

/**
 * Connects to the live track stream and reconnects with exponential backoff.
 * Returns a function that closes the connection for good.
 */
export function connectLive(handlers: LiveSocketHandlers, options: LiveSocketOptions) {
  const {
    url,
    initialDelayMs = 500,
    maxDelayMs = 10_000,
    createSocket = (target) => new WebSocket(target),
  } = options

  let socket: WebSocket | null = null
  let delay = initialDelayMs
  let retryTimer: ReturnType<typeof setTimeout> | undefined
  let stopped = false

  const open = () => {
    socket = createSocket(url)
    socket.onopen = () => {
      delay = initialDelayMs
      handlers.onOpen?.()
    }
    socket.onmessage = (event: MessageEvent<string>) => {
      try {
        handlers.onMessage(JSON.parse(event.data) as LiveMessage)
      } catch (error) {
        console.warn('Ignoring malformed live message', error)
      }
    }
    socket.onclose = (event: CloseEvent) => {
      if (stopped) return
      if (event.code === CLOSE_UNAUTHORIZED) {
        stopped = true
        handlers.onUnauthorized?.()
        return
      }
      handlers.onClose?.()
      retryTimer = setTimeout(open, delay)
      delay = Math.min(delay * 2, maxDelayMs)
    }
  }

  open()

  return () => {
    stopped = true
    clearTimeout(retryTimer)
    socket?.close()
  }
}
