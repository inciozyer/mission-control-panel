import { apiFetch } from '../../api/http'
import type { LogEvent } from '../tracks/types'
import type { Replay } from './types'

export function fetchReplay(start: Date, end: Date): Promise<Replay> {
  const params = new URLSearchParams({ start: start.toISOString(), end: end.toISOString() })
  return apiFetch<Replay>(`/api/v1/replay?${params}`)
}

export function fetchMissionEvents(missionId: string): Promise<LogEvent[]> {
  return apiFetch<LogEvent[]>(`/api/v1/events?limit=200&mission_id=${encodeURIComponent(missionId)}`)
}
