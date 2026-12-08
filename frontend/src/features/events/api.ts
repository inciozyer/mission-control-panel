import { apiFetch } from '../../api/http'
import type { LogEvent } from '../tracks/types'

export function fetchRecentEvents(limit = 100): Promise<LogEvent[]> {
  return apiFetch<LogEvent[]>(`/api/v1/events?limit=${limit}`)
}
