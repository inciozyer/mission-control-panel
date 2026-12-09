import type { GeofenceChangeMessage } from '../geofences/types'
import type { MissionChangeMessage } from '../missions/types'
import type { SensorMessage } from '../sensors/types'

// Mirrors backend/app/schemas/track.py (schema_version 1).

export type TrackKind = 'uav' | 'unit' | 'target'
export type Affiliation = 'friend' | 'hostile' | 'unknown'
export type TrackStatus = 'active' | 'lost'

export interface Track {
  id: string
  kind: TrackKind
  affiliation: Affiliation
  callsign: string
  lat: number
  lon: number
  alt_m: number
  heading_deg: number
  speed_mps: number
  status: TrackStatus
  source: string
  timestamp: string
  schema_version: number
}

export type TrackMessage = { type: 'snapshot'; tracks: Track[] } | { type: 'tracks'; tracks: Track[] }

export type LiveMessage =
  | TrackMessage
  | { type: 'event'; event: LogEvent }
  | MissionChangeMessage
  | GeofenceChangeMessage
  | SensorMessage

// Mirrors backend/app/schemas/event.py. Named LogEvent to avoid clashing with DOM Event.
export type EventType =
  | 'track_new'
  | 'track_lost'
  | 'track_reacquired'
  | 'target_detected'
  | 'proximity_alert'
  | 'proximity_cleared'
  | 'mission_submitted'
  | 'mission_approved'
  | 'mission_rejected'
  | 'mission_activated'
  | 'mission_completed'
  | 'mission_aborted'
  | 'geofence_entered'
  | 'geofence_exited'
  | 'mission_zone_exit'
  | 'mission_zone_return'

export type Severity = 'info' | 'warning' | 'critical'

export interface LogEvent {
  id: string
  ts: string
  type: EventType
  severity: Severity
  message: string
  track_id: string | null
  related_track_id: string | null
  mission_id?: string | null
  geofence_id?: string | null
  lat: number | null
  lon: number | null
}

export type LatLon = [number, number]
