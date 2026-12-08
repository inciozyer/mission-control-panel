import { create } from 'zustand'
import type { LogEvent } from '../tracks/types'

/** Events kept in the browser; older ones remain available from the API. */
export const MAX_EVENTS = 200

interface EventState {
  events: LogEvent[]
  add: (events: LogEvent[]) => void
  clear: () => void
}

/** Merge events newest first, without duplicates (the same event can come from REST and WS). */
export function mergeEvents(current: LogEvent[], incoming: LogEvent[]): LogEvent[] {
  const byId = new Map(current.map((event) => [event.id, event]))
  for (const event of incoming) byId.set(event.id, event)
  return [...byId.values()]
    .sort((a, b) => (a.ts < b.ts ? 1 : a.ts > b.ts ? -1 : 0))
    .slice(0, MAX_EVENTS)
}

export const useEventStore = create<EventState>()((set) => ({
  events: [],
  add: (incoming) => set((state) => ({ events: mergeEvents(state.events, incoming) })),
  clear: () => set({ events: [] }),
}))
