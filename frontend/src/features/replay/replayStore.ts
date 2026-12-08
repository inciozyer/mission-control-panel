import { create } from 'zustand'
import type { LogEvent } from '../tracks/types'
import { fetchMissionEvents, fetchReplay } from './api'
import type { Replay } from './types'

export const SPEEDS = [1, 4, 16] as const
export type Speed = (typeof SPEEDS)[number]

/** The API serves at most two hours per request. */
export const MAX_WINDOW_MS = 2 * 60 * 60 * 1000
const MISSION_PADDING_MS = 60 * 1000

interface ReplayState {
  enabled: boolean
  data: Replay | null
  startMs: number
  endMs: number
  /** Current playback time (ms since epoch). */
  t: number
  playing: boolean
  speed: Speed
  loading: boolean
  error: string | null
  label: string
  open: () => void
  close: () => void
  load: (start: Date, end: Date, label: string) => Promise<void>
  loadLast: (minutes: number) => Promise<void>
  loadMission: (missionId: string, name: string) => Promise<void>
  seek: (t: number) => void
  setPlaying: (playing: boolean) => void
  setSpeed: (speed: Speed) => void
  advance: (elapsedMs: number) => void
}

/**
 * Window to replay a mission: from its first event (usually "submitted") to its last
 * ("completed"/"aborted"), or until now while it is still running. Padded by a minute and
 * capped to the last two hours of that span.
 */
export function missionWindow(events: LogEvent[], now: number, stillRunning: boolean) {
  if (events.length === 0) return null
  const times = events.map((event) => Date.parse(event.ts))
  const start = Math.min(...times) - MISSION_PADDING_MS
  const end = stillRunning ? now : Math.min(now, Math.max(...times) + MISSION_PADDING_MS)
  return { start: Math.max(start, end - MAX_WINDOW_MS), end }
}

/** Start playback where the recording starts, not in an empty stretch before it. */
export function firstDataAt(data: Replay, fallback: number): number {
  const firsts = data.tracks.flatMap((track) => (track.points.length ? [track.points[0][0]] : []))
  return firsts.length ? Math.max(fallback, Math.min(...firsts)) : fallback
}

const RUNNING = new Set(['mission_submitted', 'mission_approved', 'mission_activated'])

export const useReplayStore = create<ReplayState>()((set, get) => ({
  enabled: false,
  data: null,
  startMs: 0,
  endMs: 0,
  t: 0,
  playing: false,
  speed: 4,
  loading: false,
  error: null,
  label: '',
  open: () => {
    set({ enabled: true })
    if (!get().data) void get().loadLast(15)
  },
  close: () => set({ enabled: false, playing: false }),
  load: async (start, end, label) => {
    set({ loading: true, error: null, playing: false })
    try {
      const data = await fetchReplay(start, end)
      const startMs = Date.parse(data.start)
      set({
        data,
        startMs,
        endMs: Date.parse(data.end),
        t: firstDataAt(data, startMs),
        label,
        loading: false,
      })
    } catch (error) {
      set({ loading: false, error: error instanceof Error ? error.message : 'Replay failed' })
    }
  },
  loadLast: (minutes) => {
    const end = new Date()
    return get().load(new Date(end.getTime() - minutes * 60_000), end, `Last ${minutes} min`)
  },
  loadMission: async (missionId, name) => {
    try {
      const events = (await fetchMissionEvents(missionId)).reverse()
      const last = events.at(-1)
      const window = missionWindow(events, Date.now(), last ? RUNNING.has(last.type) : false)
      if (!window) {
        set({ error: `Mission '${name}' has no recorded activity yet` })
        return
      }
      await get().load(new Date(window.start), new Date(window.end), `Mission: ${name}`)
    } catch (error) {
      set({ error: error instanceof Error ? error.message : 'Replay failed' })
    }
  },
  seek: (t) => set((state) => ({ t: Math.min(Math.max(t, state.startMs), state.endMs) })),
  setPlaying: (playing) =>
    set((state) => ({
      playing,
      // Pressing play at the end starts over.
      t: playing && state.t >= state.endMs ? state.startMs : state.t,
    })),
  setSpeed: (speed) => set({ speed }),
  advance: (elapsedMs) =>
    set((state) => {
      const t = Math.min(state.t + elapsedMs * state.speed, state.endMs)
      return { t, playing: t < state.endMs }
    }),
}))
