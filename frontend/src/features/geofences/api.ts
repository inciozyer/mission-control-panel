import { apiFetch } from '../../api/http'
import type { Geofence, GeofenceInput } from './types'

export const geofencesApi = {
  list: () => apiFetch<Geofence[]>('/api/v1/geofences'),
  create: (input: GeofenceInput) =>
    apiFetch<Geofence>('/api/v1/geofences', { method: 'POST', body: JSON.stringify(input) }),
  setActive: (id: string, active: boolean) =>
    apiFetch<Geofence>(`/api/v1/geofences/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ active }),
    }),
  remove: (id: string) => apiFetch<void>(`/api/v1/geofences/${id}`, { method: 'DELETE' }),
}
