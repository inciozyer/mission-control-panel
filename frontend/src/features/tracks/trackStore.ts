import { create } from 'zustand'
import type { LatLon, Track, TrackMessage } from './types'

/** Number of past positions kept per track to draw its trail. */
export const TRAIL_LENGTH = 60

/** A track that has not been updated for this long is shown as lost. Matches the backend. */
export const STALE_AFTER_MS = 10_000

export type ConnectionState = 'connecting' | 'open' | 'reconnecting'

interface TrackState {
  tracks: Record<string, Track>
  trails: Record<string, LatLon[]>
  /** Browser time (ms) each track was last updated; avoids trusting the server clock. */
  seenAt: Record<string, number>
  selectedId: string | null
  connection: ConnectionState
  lastMessageAt: number | null
  applyMessage: (message: TrackMessage) => void
  select: (id: string | null) => void
  setConnection: (connection: ConnectionState) => void
}

export type TrackData = Pick<TrackState, 'tracks' | 'trails' | 'seenAt'>

/** Pure update logic, kept outside the store so it is easy to unit test. */
export function reduceMessage(
  state: TrackData,
  message: TrackMessage,
  now: number = Date.now(),
): TrackData {
  const reset = message.type === 'snapshot'
  const tracks = reset ? {} : { ...state.tracks }
  const trails = reset ? {} : { ...state.trails }
  const seenAt = reset ? {} : { ...state.seenAt }

  for (const track of message.tracks) {
    tracks[track.id] = track
    seenAt[track.id] = now
    const previous = trails[track.id] ?? []
    trails[track.id] = [...previous, [track.lat, track.lon] as LatLon].slice(-TRAIL_LENGTH)
  }
  return { tracks, trails, seenAt }
}

export function isStale(seenAt: number | undefined, now: number): boolean {
  return seenAt !== undefined && now - seenAt > STALE_AFTER_MS
}

/** Tracks from external trackers are hidden this long after their last update (as on the server). */
export const EXTERNAL_RETENTION_MS = 120_000

/** Simulated tracks stay (shown as lost); camera tracks disappear once they are long gone. */
export function isExpired(track: Track, seenAt: number | undefined, now: number): boolean {
  return track.source !== 'simulator' && seenAt !== undefined && now - seenAt > EXTERNAL_RETENTION_MS
}

export const useTrackStore = create<TrackState>()((set) => ({
  tracks: {},
  trails: {},
  seenAt: {},
  selectedId: null,
  connection: 'connecting',
  lastMessageAt: null,
  applyMessage: (message) =>
    set((state) => ({ ...reduceMessage(state, message), lastMessageAt: Date.now() })),
  select: (id) => set({ selectedId: id }),
  setConnection: (connection) => set({ connection }),
}))
