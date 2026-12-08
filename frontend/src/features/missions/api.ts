import { apiFetch } from '../../api/http'
import type { Mission, MissionAction, MissionInput } from './types'

export const missionsApi = {
  list: () => apiFetch<Mission[]>('/api/v1/missions'),
  get: (id: string) => apiFetch<Mission>(`/api/v1/missions/${id}`),
  create: (input: MissionInput) =>
    apiFetch<Mission>('/api/v1/missions', { method: 'POST', body: JSON.stringify(input) }),
  update: (id: string, input: MissionInput) =>
    apiFetch<Mission>(`/api/v1/missions/${id}`, { method: 'PUT', body: JSON.stringify(input) }),
  remove: (id: string) => apiFetch<void>(`/api/v1/missions/${id}`, { method: 'DELETE' }),
  act: (id: string, action: MissionAction, note?: string) =>
    apiFetch<Mission>(`/api/v1/missions/${id}/${action}`, {
      method: 'POST',
      body: JSON.stringify({ note: note ?? null }),
    }),
}
