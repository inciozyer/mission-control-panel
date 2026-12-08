import type { Affiliation, LogEvent, TrackKind } from '../tracks/types'

// Mirrors backend/app/schemas/replay.py.

/** [timestamp ms, lat, lon, heading_deg, speed_mps] */
export type ReplayPoint = [number, number, number, number, number]

export interface ReplayTrack {
  id: string
  kind: TrackKind
  affiliation: Affiliation
  callsign: string
  points: ReplayPoint[]
}

export interface Replay {
  start: string
  end: string
  tracks: ReplayTrack[]
  events: LogEvent[]
}
