import type { LogEvent, Track } from '../features/tracks/types'

export function makeTrack(id: string, lat: number, lon = 32.85): Track {
  return {
    id,
    kind: 'uav',
    affiliation: 'friend',
    callsign: id.toUpperCase(),
    lat,
    lon,
    alt_m: 1000,
    heading_deg: 90,
    speed_mps: 30,
    status: 'active',
    source: 'simulator',
    timestamp: '2026-01-01T00:00:00Z',
    schema_version: 1,
  }
}

export function makeEvent(id: string, ts: string): LogEvent {
  return {
    id,
    ts,
    type: 'track_new',
    severity: 'info',
    message: `event ${id}`,
    track_id: 'uav-01',
    related_track_id: null,
    lat: 39.9,
    lon: 32.85,
  }
}
