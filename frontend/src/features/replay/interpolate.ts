import type { LatLon, LogEvent } from '../tracks/types'
import type { ReplayPoint, ReplayTrack } from './types'

/** Longer than this between two recorded points means the track was not reported (dropout). */
export const MAX_GAP_MS = 5_000

export interface ReplayPosition {
  lat: number
  lon: number
  heading_deg: number
  speed_mps: number
}

/** Index of the last point at or before ``t`` (binary search), or -1. */
export function lastIndexAtOrBefore(points: ReplayPoint[], t: number): number {
  let lo = 0
  let hi = points.length - 1
  let found = -1
  while (lo <= hi) {
    const mid = (lo + hi) >> 1
    if (points[mid][0] <= t) {
      found = mid
      lo = mid + 1
    } else {
      hi = mid - 1
    }
  }
  return found
}

function lerpAngle(a: number, b: number, f: number): number {
  const delta = ((((b - a) % 360) + 540) % 360) - 180
  return (a + delta * f + 360) % 360
}

/**
 * Where a track was at time ``t``, linearly interpolated between recorded points.
 * Returns null before its first point, after its last one, or inside a reporting gap.
 */
export function positionAt(track: ReplayTrack, t: number): ReplayPosition | null {
  const { points } = track
  const i = lastIndexAtOrBefore(points, t)
  if (i < 0) return null
  const [t0, lat0, lon0, hdg0, spd0] = points[i]
  const next = points[i + 1]
  if (!next) {
    return t - t0 <= MAX_GAP_MS ? { lat: lat0, lon: lon0, heading_deg: hdg0, speed_mps: spd0 } : null
  }
  const [t1, lat1, lon1, hdg1, spd1] = next
  if (t1 - t0 > MAX_GAP_MS) {
    return t - t0 <= MAX_GAP_MS ? { lat: lat0, lon: lon0, heading_deg: hdg0, speed_mps: spd0 } : null
  }
  const f = t1 === t0 ? 0 : (t - t0) / (t1 - t0)
  return {
    lat: lat0 + (lat1 - lat0) * f,
    lon: lon0 + (lon1 - lon0) * f,
    heading_deg: lerpAngle(hdg0, hdg1, f),
    speed_mps: spd0 + (spd1 - spd0) * f,
  }
}

/** Recorded positions in the ``trailMs`` before ``t``, for drawing a trail. */
export function trailAt(track: ReplayTrack, t: number, trailMs = 60_000): LatLon[] {
  const end = lastIndexAtOrBefore(track.points, t)
  if (end < 0) return []
  const start = Math.max(0, lastIndexAtOrBefore(track.points, t - trailMs))
  return track.points.slice(start, end + 1).map(([, lat, lon]) => [lat, lon] as LatLon)
}

/** Events that had happened by ``t``, newest first (the order of the live log). */
export function eventsUntil(events: LogEvent[], t: number): LogEvent[] {
  return events.filter((event) => Date.parse(event.ts) <= t).reverse()
}

/** "mm:ss" or "h:mm:ss" from milliseconds. */
export function formatDuration(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  const mmss = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  return h ? `${h}:${mmss}` : mmss
}
